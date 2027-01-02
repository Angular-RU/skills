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
    calibration = compare(candidate, baseline)
    quality = assess(candidate["tasks"], review)
    if calibration["status"] != "PASS":
        status = "FAIL"
    elif quality["status"] != "PASS":
        status = quality["status"]
    else:
        status = "PASS"
    return {"status": status, "calibration": calibration, "quality": quality}


def _snapshot(path: Path, run: int) -> dict:
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, list):
        raise ValueError("Snapshot file must contain a list of runs")
    for value in values:
        if isinstance(value, dict) and value.get("run") == run:
            return value
    raise ValueError(f"Run {run} not found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("run", type=int)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()

    candidate = _snapshot(args.candidate, args.run)
    baseline = _snapshot(args.baseline, args.run)
    review = None
    if args.review:
        reviews = json.loads(args.review.read_text(encoding="utf-8"))
        review = reviews[str(args.run)]
    result = evaluate(candidate, baseline, review)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit({"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result["status"]])
