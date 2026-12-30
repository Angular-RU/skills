"""Restricted stdio MCP bridge for dedicated message tools."""
import json
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from style_gate import PROFILES, check


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate key")
        obj[key] = value
    return obj


def parse(line):
    value = json.loads(line, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("Expected object")
    return value


def validate(config):
    if not config:
        raise ValueError("Empty policy")
    for name, rule in config.items():
        if not name or not isinstance(rule, dict) or set(rule) != {"field", "profile", "fixed"}:
            raise ValueError("Invalid rule")
        field, fixed = rule["field"], rule["fixed"]
        if (not isinstance(field, str) or not field or not isinstance(fixed, dict)
                or field in fixed or rule["profile"] not in PROFILES):
            raise ValueError("Invalid field, target or profile")


def allowed(request, config):
    if request.get("jsonrpc") != "2.0":
        return False
    method = request.get("method")
    if method in ("initialize", "notifications/initialized", "notifications/cancelled",
                  "ping", "tools/list"):
        return True
    if method != "tools/call" or request.get("id") is None:
        return False
    params = request.get("params")
    if not isinstance(params, dict) or set(params) != {"name", "arguments"}:
        return False
    rule = config.get(params["name"])
    args = params["arguments"]
    if not rule or not isinstance(args, dict):
        return False
    field = rule["field"]
    target = {key: value for key, value in args.items() if key != field}
    if json.dumps(target, sort_keys=True) != json.dumps(rule["fixed"], sort_keys=True):
        return False
    return not check(args.get(field), rule["profile"])


def bridge(config, command):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        lock = threading.Lock()

        def send(data):
            with lock:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()

        def responses():
            for line in child.stdout:
                send(line)

        reader = threading.Thread(target=responses, daemon=True)
        reader.start()
        try:
            for line in sys.stdin.buffer:
                request_id = None
                try:
                    request = parse(line)
                    request_id = request.get("id")
                    if allowed(request, config):
                        child.stdin.write(json.dumps(request, allow_nan=False).encode() + b"\n")
                        child.stdin.flush()
                        continue
                    if "id" not in request and "method" in request:
                        continue
                except (TypeError, ValueError, RecursionError):
                    request_id = request_id if type(request_id) in (int, str) else None
                error = {"jsonrpc": "2.0", "id": request_id,
                         "error": {"code": -32602, "message": "Blocked by message policy"}}
                send(json.dumps(error).encode() + b"\n")
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            reader.join(timeout=2)
        return child.returncode


if __name__ == "__main__":
    policy = parse(Path(sys.argv[1]).read_text(encoding="utf-8"))
    validate(policy)
    sys.exit(bridge(policy, sys.argv[2:]))
