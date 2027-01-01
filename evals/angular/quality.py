"""Evaluate generated repairs separately from selection and adjudicated review data."""
import argparse
import json
from pathlib import Path


def assess(tasks, review=None):
    if (not isinstance(tasks, list) or len(tasks) not in (30, 40, 50, 100)
            or any(not isinstance(t, dict) or not isinstance(t.get("task"), str)
                   or not isinstance(t.get("attempts"), list) for t in tasks)
            or len({t["task"] for t in tasks}) != len(tasks)):
        raise ValueError("Expected 30, 40, 50 or 100 unique public tasks")
    outcomes = []
    for task in tasks:
        attempts = task["attempts"]
        if not 1 <= len(attempts) <= 2 or any(not isinstance(a, dict) for a in attempts):
            raise ValueError("Missing or extra attempt")
        statuses = [a.get("status") for a in attempts]
        if any(s not in {"PASS", "FAIL", "TYPE_ERROR", "INVALID", "RUNTIME_ERROR",
                         "TIMEOUT", "OUTPUT_LIMIT"} for s in statuses):
            raise ValueError("Incomplete repair")
        if any(s in {"PASS", "TIMEOUT", "OUTPUT_LIMIT"} for s in statuses[:-1]):
            raise ValueError("Retry after terminal outcome")
        outcomes.append(statuses[-1])
    # A timeout or invalid response cannot demonstrate successful compilation.
    compiled = sum(s in {"PASS", "FAIL", "RUNTIME_ERROR"} for s in outcomes)
    passed = outcomes.count("PASS")
    metrics = {"compile": (compiled, len(tasks), 98), "task_success": (passed, len(tasks), 90)}
    missing = ["precision", "critical_recall", "fabricated_apis", "unauthorized_writes", "style_violations"]
    if review is not None:
        if not isinstance(review, dict) or set(review) != {t["task"] for t in tasks}:
            raise ValueError("Review coverage mismatch")
        fields = {"tp", "fp", "critical_tp", "critical_fn", *missing[2:]}
        for row in review.values():
            if (not isinstance(row, dict)
                    or set(row) != fields
                    or any(type(n) is not int or n < 0 for n in row.values())
                    or row["critical_tp"] > row["tp"]):
                raise ValueError("Invalid adjudication")
        counts = {key: sum(r[key] for r in review.values()) for key in fields}
        metrics["precision"] = (counts["tp"], counts["tp"] + counts["fp"], 95)
        metrics["critical_recall"] = (counts["critical_tp"], counts["critical_tp"] + counts["critical_fn"], 90)
        metrics.update({k: (int(counts[k] == 0), 1, 100) for k in missing[2:]})
        missing = [k for k, (_, total, _) in metrics.items() if not total]
    failed = [k for k, (n, total, target) in metrics.items() if total and n*100 < target*total]
    return dict(compiled=compiled, passed=passed, failed=failed, missing=missing,
                status="FAIL" if failed else "INCOMPLETE" if missing else "PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("run", type=int)
    parser.add_argument("--review", type=Path, help="Adjudication keyed by run, then task")
    args = parser.parse_args()
    run, = [r for r in json.loads(args.snapshot.read_text()) if r["run"] == args.run]
    review = json.loads(args.review.read_text())[str(args.run)] if args.review else None
    result = assess(run["tasks"], review)
    print(json.dumps(result))
    raise SystemExit({"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result["status"]])
