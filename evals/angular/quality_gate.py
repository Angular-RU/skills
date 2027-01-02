"""Combine generated-repair quality with a matched baseline.

This module never calls a model. It is the final evidence gate for a repair
snapshot: the candidate must have complete adjudication and must not regress
against a baseline produced by the same model, revision and suite.
"""
import argparse
import json
from pathlib import Path

from .calibration import compare
from .quality import assess


def evaluate(candidate: dict, baseline: dict, review: dict | None = None) -> dict:
    """Return a calibrated quality report without promoting fixture controls."""
    runs = candidate.get("run"), baseline.get("run")
    if any(type(run) is not int or run <= 0 for run in runs) or runs[0] == runs[1]:
        raise ValueError("Expected two distinct positive run IDs")
    calibration = compare(candidate, baseline)
    quality = assess(candidate["tasks"], review)
    if calibration["status"] != "PASS":
        status = "FAIL"
    elif quality["status"] != "PASS":
        status = quality["status"]
    else:
        status = "PASS"
    return {"status": status, "candidate_run": runs[0], "baseline_run": runs[1],
            "calibration": calibration, "quality": quality}


def _snapshot(path: Path, run: int) -> dict:
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, list):
        raise ValueError("Snapshot file must contain a list of runs")
    matches = [v for v in values if isinstance(v, dict) and v.get("run") == run]
    if len(matches) != 1:
        raise ValueError(f"Expected one snapshot for run {run}")
    return matches[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("run", type=int)
    parser.add_argument("--baseline-run", type=int, required=True)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()

    candidate = _snapshot(args.candidate, args.run)
    baseline = _snapshot(args.baseline, args.baseline_run)
    review = None
    if args.review:
        reviews = json.loads(args.review.read_text(encoding="utf-8"))
        review = reviews[str(args.run)]
    result = evaluate(candidate, baseline, review)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit({"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result["status"]])
