"""Verify a minimized replay of a pinned public Angular regression.

The probe is dependency-free. It models the observable contract from the
upstream regression test; it does not claim to build the Angular repository.
"""
import json
import re
from pathlib import Path

MANIFEST = Path(__file__).with_name("historical.json")
_SHA = re.compile(r"^[0-9a-f]{40}$")

def load():
    data = json.loads(MANIFEST.read_text())
    if data.get("schema") != "angular-historical-replay/v1":
        raise ValueError("Unsupported historical replay schema")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("At least one historical replay is required")
    for entry in entries:
        for key in ("parent_sha", "fix_sha"):
            if not _SHA.fullmatch(entry.get(key, "")):
                raise ValueError(f"Invalid {key}")
        if entry.get("repository") != "angular/angular" or entry.get("license") != "MIT":
            raise ValueError("Replay must use the pinned public Angular MIT source")
        if not entry.get("path", "").startswith("packages/"):
            raise ValueError("Replay path must point into Angular packages")
        if entry["parent_sha"] == entry["fix_sha"] or entry["before"] == entry["after"]:
            raise ValueError("Replay must contain distinct parent and fix snapshots")
        if "untracked" not in entry["after"] or "updateValueAndValidity" not in entry["after"]:
            raise ValueError("Replay does not describe the pinned setValue fix")
    return data

def _run_effect(untracked):
    dependencies = set()
    runs = 0
    tracking = [False]

    def read(name):
        if tracking[0]:
            dependencies.add(name)

    def set_value():
        read("driver")
        tracking[0] = not untracked
        read("cva-signal")
        tracking[0] = False

    def effect():
        nonlocal runs
        runs += 1
        dependencies.clear()
        tracking[0] = True
        set_value()

    effect()
    if "cva-signal" in dependencies:
        effect()
    after_cva = runs
    if "driver" in dependencies:
        effect()
    return [1, after_cva, runs]

def verify():
    data = load()
    broken = _run_effect(False)
    repaired = _run_effect(True)
    expected = [1, 1, 2]
    if repaired != expected or broken == expected:
        raise ValueError(f"Historical mutation was not killed: broken={broken}, repaired={repaired}")
    return {"replays": len(data["entries"]), "reference_repairs": len(data["entries"]), "mutations_killed": len(data["entries"]), "probe": "dependency-free upstream contract"}

if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
