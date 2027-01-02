"""Validate the public skill pack without importing or executing its contents."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def inventory(root):
    require(root.is_dir() and not root.is_symlink(), "Invalid skills directory")
    entries = list(root.rglob("*"))
    require(all(not p.is_symlink() and (p.is_file() or p.is_dir()) for p in entries),
            "Only regular files and directories are allowed")
    names = set()
    for folder in root.iterdir():
        require(folder.is_dir() and re.fullmatch("[a-z0-9-]{1,64}", folder.name),
                "Invalid skill directory")
        manifest = folder / "SKILL.md"
        require(manifest.is_file(), "Missing SKILL.md")
        names.add(folder.name)
    require(names, "Empty skill pack")
    for path in entries:
        if path.is_dir():
            continue
        require(path.suffix in {".md", ".py", ".json", ".yaml", ".yml"}
                and path.stat().st_size <= 1024 * 1024, "Unexpected file type or size")
        data = path.read_text(encoding="utf-8")
        require(not re.search(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
                              r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|AKIA[A-Z0-9]{16})\b", data),
                "Potential credential in skill pack")
    return names


# Agent Scan v0.7.4 maps HTTP 429 to this exact analysis error. Do not ignore
# the general analysis_error category (it also covers authentication and outages).
# See https://github.com/snyk/agent-scan/blob/v0.7.4/src/agent_scan/verify_api.py
QUOTA_MESSAGE = (
    "Daily usage limit reached for the public version of Agent-Scan. "
    "Unlock higher limits and enterprise features by contacting us at "
    "https://evo.ai.snyk.io/#contact-us."
)


def quota_blocked(result, root):
    if not isinstance(result, dict) or set(result) != {"scan_path_responses"}:
        return False
    paths = result["scan_path_responses"]
    if not isinstance(paths, list) or len(paths) != 1:
        return False
    path = paths[0]
    if not isinstance(path, dict) or set(path) - {
        "client", "path", "error", "server_risks", "skill_risks"
    }:
        return False
    expected = {str(root)}
    if root.is_relative_to(Path.home()):
        expected.add("~/" + root.relative_to(Path.home()).as_posix())
    if (path.get("path") not in expected or path.get("server_risks") != []
            or path.get("skill_risks") != []):
        return False
    error = path.get("error")
    if not isinstance(error, dict) or set(error) - {
        "message", "exception", "traceback", "is_failure", "category"
    }:
        return False
    exception = error.get("exception")
    return (error.get("category") == "analysis_error"
            and error.get("is_failure") is True
            and error.get("message") == QUOTA_MESSAGE
            and isinstance(exception, str) and exception.startswith("429,"))


def report_quota():
    message = "Snyk cloud scan BLOCKED: daily usage limit reached; no cloud security verdict."
    print(f"::warning::{message}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"### {message}\n")
    # No raw response or exception is logged.


def report_risk(skill_name, risk, detail):
    # The scanner covers this public checkout only. Report verified file coordinates
    # and controlled numeric scores; never print evidence text, URLs, or raw responses.
    print(skill_name, re.sub("[^a-zA-Z0-9_-]", "", risk))
    if not isinstance(detail, dict):
        return
    score = detail.get("score")
    if type(score) is int and 0 <= score <= 1000:
        print("  score:", score)
    folder = Path.cwd() / "skills" / skill_name
    public_paths = {p.relative_to(folder).as_posix() for p in folder.rglob("*")
                    if p.is_file() and not p.is_symlink()}
    locations = detail.get("locations")
    if not isinstance(locations, list):
        return
    for location in locations:
        start = location.get("start") if isinstance(location, dict) else None
        if not isinstance(start, dict):
            continue
        path, line = start.get("path"), start.get("line")
        if (isinstance(path, str) and path in public_paths
                and re.fullmatch(r"[a-zA-Z0-9_./-]+", path)
                and type(line) is int and 1 <= line <= 100000):
            print(f"  {path}:{line}")


# Owner-reviewed LOW locations in job 164573984451. Any bundle change expires approval.
REVIEWED_LOW = {
    "review-memory": {
        "digest": "696436510ec41b18129afd72c5a1e133e9aa1c40288bf93e6ea4ee9579594d76",
        "reason": "opt-in setup and weekly user LaunchAgent",
        "locations": {
            ("configure.md", 1), ("maintenance.md", 5), ("scripts/learn.py", 530),
            ("scripts/weekly.py", 86), ("scripts/policy.py", 69),
        },
    },
    "leave-message": {
        # Recomputed from the reviewed Git tree 0dbd7e02691b8a86ce52973694d99455076a33bb.
        "digest": "d8effa30f58a23e865cdeff0b3475679a3b5dfb2bf454026fc75de5ecec81e86",
        "reason": "user-configured MCP stdio child process",
        "locations": {("references/style-quality-gate.md", 36), ("scripts/mcp_gate.py", 63)},
    },
}


def skill_digest(folder):
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(folder).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def reviewed_low(skill_name, risk, detail):
    approval = REVIEWED_LOW.get(skill_name)
    if (approval is None or risk != "modifying_system_services"
            or not isinstance(detail, dict) or set(detail) != {"score", "evidence", "locations"}
            or type(detail["score"]) is not int or detail["score"] != 100
            or not isinstance(detail["evidence"], str) or not detail["evidence"].strip()):
        return False
    locations = detail["locations"]
    if not isinstance(locations, list) or len(locations) != len(approval["locations"]):
        return False
    starts = set()
    for location in locations:
        if not isinstance(location, dict) or set(location) - {"start", "end"}:
            return False
        start = location.get("start")
        if (not isinstance(start, dict) or not isinstance(start.get("path"), str)
                or type(start.get("line")) is not int):
            return False
        starts.add((start["path"], start["line"]))
        end = location.get("end")
        if end is not None and (not isinstance(end, dict) or end.get("path") != start["path"]
                                or type(end.get("line")) is not int or end["line"] < start["line"]):
            return False
    return (starts == approval["locations"]
            and skill_digest(Path.cwd() / "skills" / skill_name) == approval["digest"])


def report_reviewed_low(skill_name):
    message = (f"Snyk reported a reviewed LOW exception: {skill_name} modifying_system_services "
               f"(100/1000) for {REVIEWED_LOW[skill_name]['reason']}. "
               "Source fingerprint and locations match the owner-approved review. Not a risk-free verdict.")
    print(f"::warning::{message}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"### {message}\n")


def check_response(result, names, cloud):
    paths = result["scan_path_responses"] if cloud else list(result.values())
    require(len(paths) == 1, "Expected exactly one scan path")
    path = paths[0]
    require(not path.get("error") and not path["server_risks" if cloud else "servers"],
            "Unexpected servers or scan error")
    skills = path["skill_risks" if cloud else "skills"]
    require(len(skills) == len(names) and {s["name"] for s in skills} == names,
            "Incomplete skill coverage")
    findings = 0
    reviewed = 0
    for skill in skills:
        require(not skill.get("error") and skill["files"], "Skill inspection failed")
        if cloud:
            for risk, detail in skill["risk_indexes"].items():
                report_risk(skill["name"], risk, detail)
                if reviewed_low(skill["name"], risk, detail):
                    reviewed += 1
                    report_reviewed_low(skill["name"])
                else:
                    findings += 1
    require(not findings, "Snyk reported security risks")
    if reviewed:
        print(f"Checked {len(names)} skills (cloud scan; {reviewed} reviewed LOW exceptions)")
    else:
        print(f"Checked {len(names)} skills ({'cloud scan' if cloud else 'local inventory'})")


if __name__ == "__main__":
    root = Path.cwd() / "skills"
    names = inventory(root)
    if len(sys.argv) == 3 and sys.argv[1] == "--response":
        result = json.loads(Path(sys.argv[2]).read_bytes())
        if quota_blocked(result, root):
            report_quota()
        else:
            check_response(result, names, True)
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                    print("cloud=verified", file=output)
    else:
        require(not sys.argv[1:], "Invalid mode")
        raw = subprocess.check_output(
            ["snyk-agent-scan", "inspect", "--json", str(root)],
            cwd=root.parent.parent, timeout=300, stdin=subprocess.DEVNULL,
        )
        check_response(json.loads(raw), names, False)
