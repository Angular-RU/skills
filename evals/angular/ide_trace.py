"""Fail-closed validation for public Angular IDE toolchain traces.

The validator is model-free. It accepts only sanitized evidence from a real
IDE session and reports an explicit blocked fallback when no IDE was available.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

CLIENTS = {"jetbrains", "vscode"}
CHECKS = {"template", "nx", "taiga-import"}
FALLBACKS = {"compiler-only", "nx-only", "unavailable"}
SAFE_PROJECT = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$")


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {name}")
    return value.strip()


def verify(trace: dict) -> dict:
    if not isinstance(trace, dict):
        raise ValueError("Trace must be an object")

    status = _text(trace.get("status"), "status")
    if status == "BLOCKED":
        fallback = _text(trace.get("fallback"), "fallback")
        if fallback not in FALLBACKS:
            raise ValueError("Unsupported fallback")
        if trace.get("ide_started") is True:
            raise ValueError("Blocked trace cannot claim an IDE session")
        return {"status": "BLOCKED", "fallback": fallback}

    if status != "PASS":
        raise ValueError("Status must be PASS or BLOCKED")
    if trace.get("ide_started") is not True:
        raise ValueError("PASS requires an IDE session")
    if trace.get("network") is not False or trace.get("write_access") is not False:
        raise ValueError("IDE evidence must be offline and read-only")

    client = _text(trace.get("client"), "client").casefold()
    if client not in CLIENTS:
        raise ValueError("Unsupported IDE client")
    _text(trace.get("client_version"), "client_version")
    _text(trace.get("angular_version"), "angular_version")
    project = _text(trace.get("project"), "project")
    if project.startswith("/") or ".." in project.split("/") or not SAFE_PROJECT.fullmatch(project):
        raise ValueError("Project must be a safe relative path")

    checks = trace.get("checks")
    if not isinstance(checks, list) or set(checks) != CHECKS:
        raise ValueError("Expected template, nx and taiga-import checks")
    diagnostics = trace.get("diagnostics")
    if not isinstance(diagnostics, list) or not diagnostics:
        raise ValueError("Missing diagnostics")
    for item in diagnostics:
        if not isinstance(item, dict):
            raise ValueError("Invalid diagnostic")
        _text(item.get("file"), "diagnostic file")
        _text(item.get("level"), "diagnostic level")
        _text(item.get("code"), "diagnostic code")

    return {
        "status": "PASS",
        "client": client,
        "client_version": trace["client_version"].strip(),
        "angular_version": trace["angular_version"].strip(),
        "project": project,
        "checks": sorted(checks),
        "diagnostics": len(diagnostics),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    report = verify(json.loads(args.trace.read_text(encoding="utf-8")))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] in {"PASS", "BLOCKED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
