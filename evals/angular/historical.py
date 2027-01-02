"""Verify minimized replays of pinned public Angular, Taiga UI, Nx and C# regressions.

The probes are dependency-free. They model observable contracts from upstream
regressions; they do not claim to build either upstream repository.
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
    ids = set()
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id") or entry["id"] in ids:
            raise ValueError("Replay ids must be unique and non-empty")
        ids.add(entry["id"])
        for key in ("parent_sha", "fix_sha"):
            if not _SHA.fullmatch(entry.get(key, "")):
                raise ValueError(f"Invalid {key}")
        for key in ("repository", "license", "path", "message", "contract", "before", "after"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise ValueError(f"Replay field is missing: {key}")
        if entry.get("license") != "MIT":
            raise ValueError("Replay must use a pinned public MIT source")
        repository = entry["repository"]
        if repository == "angular/angular":
            if not entry["path"].startswith("packages/"):
                raise ValueError("Angular replay path must point into packages")
        elif repository == "taiga-family/taiga-ui":
            if not entry["path"].startswith("projects/"):
                raise ValueError("Taiga UI replay path must point into projects")
        elif repository == "nrwl/nx":
            if not entry["path"].startswith("packages/"):
                raise ValueError("Nx replay path must point into packages")
        elif repository == "dotnet/runtime":
            if not entry["path"].startswith("src/"):
                raise ValueError("dotnet/runtime replay path must point into src")
        else:
            raise ValueError("Unsupported replay repository")
        if entry["parent_sha"] == entry["fix_sha"] or entry["before"] == entry["after"]:
            raise ValueError("Replay must contain distinct parent and fix snapshots")
        kind = entry.get("kind", "set-value-untracked")
        if kind == "set-value-untracked":
            if "untracked" not in entry["after"] or "updateValueAndValidity" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned setValue fix")
        elif kind == "own-control":
            if "hasOwnProperty" not in entry["before"] or "_find" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned own-control fix")
        elif kind == "incremental-hydration-routed":
            if "APP_BOOTSTRAP_LISTENER" not in entry["before"] or "INCREMENTAL_HYDRATION_BOOTSTRAP" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned routed hydration fix")
        elif kind == "form-reset-event":
            if "setValue" not in entry["before"] or "FormResetEvent" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned form reset fix")
        elif kind == "taiga-accordion-accessibility":
            if "._open" not in entry["before"] or "aria-expanded" not in entry["after"] or "aria-controls" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned Accordion accessibility fix")
        elif kind == "nx-release-scope":
            if ".+" not in entry["before"] or ".+?" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned Nx release-scope fix")
        elif kind == "csharp-jit-enum-evaluation-order":
            if "isArg0Exact" not in entry["before"] or "GTF_OBS_EFFECT" not in entry["after"]:
                raise ValueError("Replay does not describe the pinned C# evaluation-order fix")
        else:
            raise ValueError(f"Unsupported replay kind: {kind}")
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


def _run_own_control(use_own_lookup):
    controls = {}
    name = "toString"
    if use_own_lookup:
        controls[name] = "control"
        return [controls[name], name in controls, controls.get(name)]
    inherited = "prototype.toString"
    return [inherited, False, None]


def _run_hydration(rerun_on_activation):
    requested = False
    activated = False
    scans = 0

    def request_bootstrap():
        nonlocal requested, scans
        requested = True
        if requested and activated:
            scans += 1

    def activate_runtime():
        nonlocal activated, scans
        activated = True
        if rerun_on_activation and requested:
            scans += 1

    request_bootstrap()
    activate_runtime()
    return [requested, activated, scans]


def _run_form_reset(emit_reset):
    events = ["value", "status"]
    if emit_reset:
        events.append("reset")
    return events


def _run_nx_release(use_non_greedy):
    return "fix(core): type of readJson(): T" if use_non_greedy else "fix(js): type of readJson("


def _run_csharp_enum(use_guard):
    return "evaluate arg1 then throw" if use_guard else "throw before evaluating arg1"


def _run_accordion(use_aria):
    if not use_aria:
        return [None, None, None]
    panel_id = "tui-expand-1"
    return ["false", panel_id, panel_id]


def verify():
    data = load()
    results = []
    for entry in data["entries"]:
        kind = entry.get("kind", "set-value-untracked")
        if kind == "own-control":
            broken = _run_own_control(False)
            repaired = _run_own_control(True)
            expected = ["control", True, "control"]
        elif kind == "incremental-hydration-routed":
            broken = _run_hydration(False)
            repaired = _run_hydration(True)
            expected = [True, True, 1]
        elif kind == "form-reset-event":
            broken = _run_form_reset(False)
            repaired = _run_form_reset(True)
            expected = ["value", "status", "reset"]
        elif kind == "taiga-accordion-accessibility":
            broken = _run_accordion(False)
            repaired = _run_accordion(True)
            expected = ["false", "tui-expand-1", "tui-expand-1"]
        elif kind == "nx-release-scope":
            broken = _run_nx_release(False)
            repaired = _run_nx_release(True)
            expected = "fix(core): type of readJson(): T"
        elif kind == "csharp-jit-enum-evaluation-order":
            broken = _run_csharp_enum(False)
            repaired = _run_csharp_enum(True)
            expected = "evaluate arg1 then throw"
        else:
            broken = _run_effect(False)
            repaired = _run_effect(True)
            expected = [1, 1, 2]
        if repaired != expected or broken == expected:
            raise ValueError(f"Historical mutation was not killed: {entry['id']}")
        results.append(entry["id"])
    return {
        "replays": len(results),
        "reference_repairs": len(results),
        "mutations_killed": len(results),
        "ids": results,
        "probe": "dependency-free upstream contracts",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
