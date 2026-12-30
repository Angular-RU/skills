"""Execute explicitly approved local validation commands; retain metadata only."""
import argparse
import hashlib
import json
import os
import re
import signal
import sqlite3
import subprocess
import tempfile
import time
import uuid
from xml.parsers import expat
from pathlib import Path

ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
LIMIT = 4 * 1024 * 1024
KINDS = {"exit", "unittest", "trx"}


def read_json(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("JSON too large")
    return json.loads(path.read_text(encoding="utf-8"))


def plan_checks(plan):
    if not isinstance(plan, dict) or set(plan) != {"checks"} or not isinstance(plan["checks"], list):
        raise ValueError("expected checks array")
    checks = plan["checks"]
    if not 1 <= len(checks) <= 64:
        raise ValueError("expected 1-64 checks")
    seen = set()
    for c in checks:
        if not isinstance(c, dict) or set(c) != {"id", "kind", "argv", "timeout"}:
            raise ValueError("invalid check fields")
        if not isinstance(c["id"], str) or not ID.fullmatch(c["id"]) or c["id"] in seen:
            raise ValueError("invalid or duplicate check id")
        seen.add(c["id"])
        if c["kind"] not in KINDS or type(c["timeout"]) is not int or not 1 <= c["timeout"] <= 3600:
            raise ValueError("invalid check kind or timeout")
        if not isinstance(c["argv"], list) or not c["argv"] or not all(
            isinstance(a, str) and a and "\x00" not in a for a in c["argv"]
        ):
            raise ValueError("expected nonempty argv")
        if c["kind"] == "trx" and "{results}" not in c["argv"]:
            raise ValueError("TRX check must have a separate {results} argument")
    return checks


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL, timeout=15
    ).decode().strip()


def checkout_state(root):
    sha = git(root, "rev-parse", "HEAD")
    if not SHA.fullmatch(sha):
        raise ValueError("invalid revision")
    # Include individual untracked paths, even inside an already dirty directory.
    # Keep names in process memory only; the report retains just the dirty flag.
    changes = subprocess.check_output(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all", "-z"],
        stderr=subprocess.DEVNULL, timeout=15,
    )
    return sha, changes


def revision(root):
    sha, changes = checkout_state(root)
    return sha, bool(changes)


def unittest_counts(data):
    matches = re.findall(rb"^Ran ([0-9]+) tests? in [0-9.]+s\r?$", data, re.M)
    summaries = re.findall(rb"^(OK|FAILED)(?: \(([^\r\n]*)\))?\r?$", data, re.M)
    if len(matches) != 1 or len(summaries) != 1:
        return None
    total = int(matches[0])
    outcome, details = summaries[0]
    values = {}
    if details:
        for part in details.split(b", "):
            key, sep, value = part.partition(b"=")
            if not sep or not value.isdigit() or key in values or key not in {
                b"failures", b"errors", b"skipped", b"expected failures", b"unexpected successes"
            }:
                return None
            values[key] = int(value)
    failed = sum(values.get(k, 0) for k in (b"failures", b"errors", b"unexpected successes"))
    skipped = sum(values.get(k, 0) for k in (b"skipped", b"expected failures"))
    if failed + skipped > total or (outcome == b"OK") != (failed == 0):
        return None
    return {"total": total, "passed": total - failed - skipped, "failed": failed, "skipped": skipped}


def trx_counter(raw):
    """Read the run outcome and counters. Reject DTDs before processing entities."""
    prefix = "http://microsoft.com/schemas/VisualStudio/TeamTest/2010|"
    target = [prefix + tag for tag in ("TestRun", "ResultSummary", "Counters")]
    stack, matches = [], []

    def reject_doctype(*args):
        raise ValueError("Unexpected DTD")

    def start(name, attrs):
        stack.append(name)
        if stack == target[:-1] and attrs.get("outcome", "Completed") != "Completed":
            raise ValueError("TRX run did not complete successfully")
        if stack == target:
            matches.append(attrs)

    parser = expat.ParserCreate(namespace_separator="|")
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: stack.pop()
    parser.Parse(raw, True)
    if len(matches) != 1:
        raise ValueError("Expected one TRX counter")
    return matches[0]


def trx_counts(directory):
    counts = dict(total=0, passed=0, failed=0, skipped=0)
    files = sorted(directory.glob("*.trx"))
    if not files or len(files) > 64:
        return None
    for path in files:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
            return None
        raw = path.read_bytes()
        try:
            counter = trx_counter(raw)
            total, executed, passed, failed = (int(counter[k]) for k in
                                                ("total", "executed", "passed", "failed"))
            # Any other executed outcome (aborted, timeout, etc.) is not a pass.
            if not 0 <= passed + failed <= executed <= total or passed < 0 or failed < 0 or total == 0:
                return None
            counts["total"] += total
            counts["passed"] += passed
            counts["failed"] += executed - passed
            counts["skipped"] += total - executed
        except (expat.ExpatError, KeyError, ValueError, LookupError):
            return None
    return counts


def status(kind, exit_code, reason, tests):
    if reason not in {"completed", "policy-failure", "evidence-limit"}:
        return "BLOCKED"
    if exit_code != 0 or reason != "completed":
        return "FAIL"
    if kind == "exit":
        return "PASS"
    if tests is None or tests["total"] == 0 or tests["passed"] == 0:
        return "FAIL"
    return "PASS" if tests["failed"] == 0 and tests["skipped"] == 0 else "FAIL"


PROFILE_EVIDENCE_VERSION = 2


def run_check(check, root, block=None, inspect=None, parse_counts=None):
    if block:
        return dict(id=check["id"], kind=check["kind"], status="BLOCKED", reason=block,
                    durationMs=0, tests=None, outputSha256=None, exitCode=None)
    started = time.monotonic()
    exit_code, reason, tests, digest = None, "unavailable", None, None
    with tempfile.TemporaryDirectory(prefix="execution-harness-") as directory:
        results = Path(directory)
        argv = [str(results) if a == "{results}" else a for a in check["argv"]]
        # No shell, no inherited application credentials. This is not a sandbox.
        env = {k: os.environ[k] for k in ("PATH", "HOME", "USERPROFILE", "SystemRoot",
               "WINDIR", "TMP", "TEMP", "TMPDIR", "LANG", "LC_ALL") if k in os.environ}
        env.update(DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", PYTHONDONTWRITEBYTECODE="1")
        if check["kind"] == "summary":
            env.update(DOTNET_CLI_UI_LANGUAGE="en-US", NO_COLOR="1")
        with tempfile.TemporaryFile() as output:
            try:
                process = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                           stdout=output, stderr=subprocess.STDOUT,
                                           start_new_session=os.name == "posix")
                try:
                    exit_code = process.wait(timeout=check["timeout"])
                    reason = "completed"
                except subprocess.TimeoutExpired:
                    if os.name == "posix":
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    else:
                        process.kill()
                    process.wait()
                    reason = "timeout"
            except OSError:
                pass
            output.seek(0)
            data = output.read(LIMIT + 1)
            if len(data) <= LIMIT:
                digest = hashlib.sha256(data).hexdigest()
                if reason == "completed" and inspect:
                    reason = inspect(data, exit_code)
                if reason == "completed" and check["kind"] == "unittest":
                    tests = unittest_counts(data)
                if reason == "completed" and check["kind"] == "summary":
                    tests = parse_counts(data) if parse_counts else None
                    if tests is None and exit_code == 0:
                        reason = "missing-evidence"
            if len(data) > LIMIT and reason == "completed":
                reason = "evidence-limit"
            if reason == "completed" and check["kind"] == "trx":
                tests = trx_counts(results)
    return dict(id=check["id"], kind=check["kind"], exitCode=exit_code,
                reason=reason, tests=tests, outputSha256=digest,
                durationMs=int((time.monotonic() - started) * 1000),
                status=status(check["kind"], exit_code, reason, tests))


def quality_gate(report, checks):
    """Derive the verdict from recorded evidence and the trusted plan, not agent prose."""
    if not checks or not isinstance(report, dict) or set(report) - {"diagnostics", "summary", "gates"} != {
        "schemaVersion", "runId", "revision", "dirty", "planSha256", "checks"
    } or report["schemaVersion"] != 1:
        return False
    if not isinstance(report["revision"], str) or not SHA.fullmatch(report["revision"]):
        return False
    if type(report["dirty"]) is not bool or not isinstance(report["runId"], str):
        return False
    if not re.fullmatch(r"[0-9a-f]{32}", report["runId"]):
        return False
    if report["planSha256"] != plan_hash(checks):
        return False
    rows = report["checks"]
    if not isinstance(rows, list) or len(rows) != len(checks):
        return False
    for row, check in zip(rows, checks):
        if not isinstance(row, dict) or set(row) != {
            "id", "kind", "exitCode", "reason", "tests", "outputSha256", "durationMs", "status"
        }:
            return False
        if row["id"] != check["id"] or row["kind"] != check["kind"]:
            return False
        if row["reason"] != "completed" or type(row["exitCode"]) is not int or row["exitCode"] != 0:
            return False
        if type(row["durationMs"]) is not int or row["durationMs"] < 0:
            return False
        if not isinstance(row["outputSha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", row["outputSha256"]):
            return False
        tests = row["tests"]
        if check["kind"] == "exit":
            if tests is not None:
                return False
        elif (not isinstance(tests, dict) or set(tests) != {"total", "passed", "failed", "skipped"}
              or any(type(v) is not int or v < 0 for v in tests.values())
              or tests["total"] != tests["passed"] + tests["failed"] + tests["skipped"]):
            return False
        if row["status"] != "PASS" or status(row["kind"], row["exitCode"], row["reason"], tests) != "PASS":
            return False
    return (("summary" not in report or report["summary"] == summarize(rows))
            and report.get("gates", {}) == group_gates(checks, rows))


def plan_hash(checks):
    return hashlib.sha256(json.dumps(checks, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save_history(path, report, passed):
    # Opt-in, separate from review-memory; no command arguments or raw tool output.
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            revision TEXT NOT NULL, passed INTEGER NOT NULL, report TEXT NOT NULL)""")
        db.execute("INSERT INTO runs(id, revision, passed, report) VALUES (?, ?, ?, ?)",
                   (report["runId"], report["revision"], int(passed), json.dumps(report)))


def execute(root, checks):
    sha, changes = checkout_state(root)
    rows = []
    for check in checks:
        row = run_check(check, root)
        if checkout_state(root) != (sha, changes):
            row.update(reason="checkout-changed", status="BLOCKED")
        rows.append(row)
    return dict(schemaVersion=1, runId=uuid.uuid4().hex, revision=sha, dirty=bool(changes),
                planSha256=plan_hash(checks), checks=rows)


def summarize(rows):
    counts = {key: sum(r["status"] == key for r in rows) for key in ("PASS", "FAIL", "BLOCKED")}
    verdict = "FAIL" if counts["FAIL"] else "INCOMPLETE" if counts["BLOCKED"] else "PASS"
    return dict(counts, verdict=verdict)


def group_gates(checks, rows):
    """Report each trusted profile group independently without relaxing the gate."""
    groups = {}
    for check, row in zip(checks, rows, strict=True):
        if "group" in check:
            groups.setdefault(check["group"], []).append(row)
    result = {key: summarize(items)["verdict"] for key, items in groups.items()}
    tests = [row for row in rows if row["kind"] != "exit"]
    if groups and tests:
        executed = [row for row in tests if row["tests"] and
                    row["tests"]["passed"] + row["tests"]["failed"] > 0]
        result["executedRegression"] = summarize(executed)["verdict"] if executed else "INCOMPLETE"
        result["coverage"] = "PASS" if len(executed) == len(tests) and all(
            row["reason"] == "completed" and not row["tests"]["skipped"] for row in executed
        ) else "INCOMPLETE"
    return result


def profile_report(root, plan, ready, prepare):
    sha, changes = checkout_state(root)
    checks, rows, info = prepare(root, plan, ready, run_check)
    if not checks or len(checks) != len(rows):
        raise ValueError("invalid profile results")
    if checkout_state(root) != (sha, changes):
        for row in rows:
            if row["status"] == "PASS":
                row.update(reason="checkout-changed", status="BLOCKED")
    report = dict(schemaVersion=1, runId=uuid.uuid4().hex, revision=sha, dirty=bool(changes),
                  planSha256=plan_hash(checks), checks=rows, diagnostics=info)
    report["gates"] = group_gates(checks, rows)
    return report, checks


def main(prepare=None, readiness=()):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--plan", type=Path, required=True, help="operator-reviewed validation plan")
    parser.add_argument("--report", type=Path, required=True, help="new report file outside checkout")
    parser.add_argument("--history", type=Path, help="optional local SQLite path outside checkout")
    parser.add_argument("--approved", action="store_true", help="confirm commands and isolation were reviewed")
    parser.add_argument("--ready", action="append", default=[],
                        choices=readiness,
                        help="independently confirmed environment or approved restore sources")
    args = parser.parse_args()
    if not args.approved:
        parser.error("explicit approval is required; do not run untrusted commands")
    try:
        root = Path(git(args.root, "rev-parse", "--show-toplevel")).resolve()
        for path in (args.report, args.history):
            if path is not None and path.resolve().is_relative_to(root):
                raise ValueError("report and history must be outside checkout")
        if args.report.exists() or (args.history and args.report.resolve() == args.history.resolve()):
            raise ValueError("report must be a new file, separate from history")
        plan = read_json(args.plan)
        if prepare is not None:
            report, checks = profile_report(root, plan, args.ready, prepare)
        else:
            checks = plan_checks(plan)
            report = execute(root, checks)
        report["summary"] = summarize(report["checks"])
        passed = quality_gate(report, checks)
        with args.report.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2)
            file.write("\n")
        if args.history:
            save_history(args.history, report, passed)
        print(report["summary"]["verdict"], "gate=PASS" if passed else "gate=FAIL")
        return 0 if passed else 1
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, sqlite3.Error):
        # Do not expose paths, command arguments, or raw exception messages.
        print("BLOCKED: invalid inputs, unavailable Git, or evidence storage failure")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
