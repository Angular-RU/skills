"""Run a single generated TypeScript expression in a disposable, offline Angular project."""
import json
import os
import re
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
IMAGE = "node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202"
OUTPUT_LIMIT = 16384
CHECK = ["node", "node_modules/typescript/bin/tsc", "--ignoreConfig", "--noEmit",
         "--types", "node", "--module", "nodenext", "--target", "es2022", "--strict", "false",
         "--skipLibCheck", "--allowImportingTsExtensions", "answer.ts"]


def fixtures():
    return json.loads(subprocess.check_output(["node", "export.ts"], cwd=HERE, timeout=30))


def write_project(root, case, expression):
    files = {"answer.ts": case["imports"] + "\nexport default (\n" + expression + "\n);\n",
             "probe.ts": case["probe"], "package.json": '{"type":"module"}'}
    for name, content in files.items():
        file = root / name
        file.write_text(content, encoding="utf-8")
        file.chmod(0o444)
    root.chmod(0o755)


def command(name, root, deps, image):
    return ["docker", "run", "--rm", "--pull=never", "--name", name, "--network=none",
            "--user=65534:65534", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--memory=768m", "--memory-swap=768m", "--cpus=1", "--pids-limit=48",
            "--ulimit", "nofile=128:128", "--ulimit", "core=0", "--log-driver=none",
            "--mount", f"type=bind,source={root},target=/work,readonly",
            "--mount", f"type=bind,source={deps},target=/work/node_modules,readonly",
            "--workdir=/work", "--entrypoint=/bin/sh", image, "-c",
            " ".join(CHECK) + " --pretty false || exit 41; exec node probe.ts"]


def bounded(argv, timeout):
    deadline = time.monotonic() + timeout
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as child, selectors.DefaultSelector() as ready:
        ready.register(child.stdout, selectors.EVENT_READ)
        data = bytearray()
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not ready.select(left):
                    return "TIMEOUT", None
                part = os.read(child.stdout.fileno(), 4096)
                if not part:
                    break
                data.extend(part)
                if len(data) > OUTPUT_LIMIT:
                    return "OUTPUT_LIMIT", None
            code = child.wait(timeout=max(0, deadline - time.monotonic()))
            if code in (125, 126, 127):
                return "BLOCKED", None
            if code:
                return ("TYPE_ERROR", bytes(data)) if code == 41 else ("RUNTIME_ERROR", None)
            return "OK", bytes(data)
        except subprocess.TimeoutExpired:
            return "TIMEOUT", None
        finally:
            if child.poll() is None:
                child.kill()


def grade(raw, expected):
    try:
        actual = json.loads(raw)
        return "PASS" if json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True) else "FAIL"
    except (ValueError, TypeError, RecursionError):
        return "INVALID"


def image_id():
    return subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                                   text=True, timeout=10).strip()


def diagnostics(data):
    # Only compiler locations in the editable file. Never forward raw output,
    # test code, expected values, paths or user-controlled diagnostic messages.
    hints = {"2304": "unknown name, use an existing import or parameter",
             "2339": "property missing on this type", "2322": "incompatible assignment",
             "2345": "incompatible argument", "2554": "wrong number of arguments",
             "2769": "no matching overload", "1005": "missing syntax token",
             "7006": "implicit any", "1128": "invalid statement or declaration"}
    matches = re.findall(r"^answer[.]ts[(]([0-9]{1,6}),([0-9]{1,6})[)]: error TS([0-9]{4,5}):",
                         data.decode("utf-8", "replace"), re.MULTILINE)
    return [f"TS{code} at answer.ts({line},{column}): {hints.get(code, 'check types and syntax')}"
            for line, column, code in matches[:3]]


def run(case, expression, image, timeout=25, deps=HERE / "node_modules", *, feedback=None):
    if not isinstance(expression, str) or not 0 < len(expression.encode()) <= 8192:
        return "INVALID"
    if not (deps / "typescript/bin/tsc").is_file() or not (deps / "@angular/core/package.json").is_file():
        return "BLOCKED"
    name = "ng-eval-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        write_project(root, case, expression)
        (root / "node_modules").mkdir(mode=0o755)
        try:
            status, data = bounded(command(name, root, deps, image), timeout)
        finally:
            subprocess.run(["docker", "rm", "-f", name], timeout=15, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    if status == "TYPE_ERROR" and feedback is not None:
        feedback.extend(diagnostics(data or b""))
    return grade(data, case["expected"]) if status == "OK" else status


def smoke():
    os.environ["SANDBOX_CANARY"] = "host-only"
    image = image_id()
    tasks = {case["id"]: case for case in fixtures()}
    for key in ("form-reset", "search-race", "optional-provider", "selection-reset", "query-tags"):
        case = tasks[key]
        for field, expected in (("original", "FAIL"), ("solution", "PASS")):
            status = run(case, case[field], image)
            print(key, field, status, flush=True)
            if status != expected:
                raise RuntimeError(f"Unexpected {key} {field} result")
    case = tasks["form-reset"]
    controls = [
        ("TIMEOUT", "() => {while(true) {}}"),
        ("OUTPUT_LIMIT", "() => console.log('x'.repeat(40000))"),
        ("TYPE_ERROR", "() => missingName"),
        ("PASS", """(name) => {
            const fs = process.getBuiltinModule('node:fs');
            const os = process.getBuiltinModule('node:os');
            if (process.getuid() !== 65534 || process.env.GITHUB_TOKEN || process.env.SANDBOX_CANARY ||
                fs.existsSync('/var/run/docker.sock') ||
                Object.keys(os.networkInterfaces()).some(n => n !== 'lo')) throw Error();
            try { fs.writeFileSync('probe.ts','bad'); }
            catch (e) {
                if (['EROFS','EACCES'].includes(e.code)) return new FormControl(name, {nonNullable:true});
            }
            throw Error();
        }"""),
    ]
    for expected, expr in controls:
        feedback = []
        status = run(case, expr, image, timeout=12, feedback=feedback)
        if expected == "TYPE_ERROR" and not any("TS2304" in line for line in feedback):
            raise RuntimeError("Missing compiler feedback")
        print("isolation", expected, status, flush=True)
        if status != expected:
            raise RuntimeError("Isolation control failed")
    if run(case, case["solution"], image, deps=HERE/"missing") != "BLOCKED":
        raise RuntimeError("Missing dependencies must block execution")
    if run(case, case["solution"], image) != "PASS":
        raise RuntimeError("Fresh project failed after isolation checks")


if __name__ == "__main__":
    smoke()
