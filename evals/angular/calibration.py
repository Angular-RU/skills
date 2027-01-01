"""Compare generated repair outcomes with a matched baseline.

This module never calls a model. It validates that two public snapshots are
comparable and reports per-task regressions without turning fixture controls
into model evidence.
"""
from collections.abc import Mapping, Sequence

from .quality import assess

_STATUSES = {
    "PASS": 3,
    "FAIL": 2,
    "RUNTIME_ERROR": 2,
    "TYPE_ERROR": 1,
    "INVALID": 0,
    "TIMEOUT": 0,
    "OUTPUT_LIMIT": 0,
}


def _snapshot(value, name):
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} snapshot must be an object")
    for key in ("model", "revision", "suite", "tasks"):
        if not isinstance(value.get(key), (str, list) if key == "tasks" else str):
            raise ValueError(f"Missing {name} snapshot field: {key}")
    if not value["model"].strip() or not value["revision"].strip() or not value["suite"].strip():
        raise ValueError(f"Missing {name} snapshot identity")
    tasks = value["tasks"]
    if not isinstance(tasks, list):
        raise ValueError(f"{name} tasks must be a list")
    assess(tasks)
    by_id = {task["task"]: task for task in tasks}
    if len(by_id) != len(tasks):
        raise ValueError(f"Duplicate {name} task")
    return by_id


def _outcome(task, name):
    attempts = task["attempts"]
    status = attempts[-1]["status"]
    if status not in _STATUSES:
        raise ValueError(f"Unsupported {name} outcome")
    if status in {"INVALID", "TIMEOUT", "OUTPUT_LIMIT"}:
        raise ValueError(f"Incomplete {name} outcome")
    return status


def compare(candidate, baseline):
    """Return a paired calibration report for two matched snapshots."""
    candidate_tasks = _snapshot(candidate, "candidate")
    baseline_tasks = _snapshot(baseline, "baseline")
    if (candidate["model"], candidate["revision"], candidate["suite"]) != (
            baseline["model"], baseline["revision"], baseline["suite"]):
        raise ValueError("Snapshots are not matched")
    if set(candidate_tasks) != set(baseline_tasks):
        raise ValueError("Task coverage mismatch")

    regressions = []
    improvements = []
    for task_id in sorted(candidate_tasks):
        candidate_status = _outcome(candidate_tasks[task_id], "candidate")
        baseline_status = _outcome(baseline_tasks[task_id], "baseline")
        delta = _STATUSES[candidate_status] - _STATUSES[baseline_status]
        row = dict(task=task_id, candidate=candidate_status, baseline=baseline_status, delta=delta)
        if delta < 0:
            regressions.append(row)
        elif delta > 0:
            improvements.append(row)

    candidate_quality = assess(list(candidate_tasks.values()))
    baseline_quality = assess(list(baseline_tasks.values()))
    return dict(
        model=candidate["model"],
        revision=candidate["revision"],
        suite=candidate["suite"],
        candidate_passed=candidate_quality["passed"],
        baseline_passed=baseline_quality["passed"],
        candidate_compiled=candidate_quality["compiled"],
        baseline_compiled=baseline_quality["compiled"],
        improvements=improvements,
        regressions=regressions,
        status="FAIL" if regressions else "PASS",
    )
