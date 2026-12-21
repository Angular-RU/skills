"""Count human decisions for paired review fixtures without calling a model."""

import argparse
import json
from pathlib import Path


def score(cases, decisions):
    expected = {}
    for case in cases:
        key = case["id"]
        pair, _, variant = key.rpartition("-")
        if not pair or variant not in ("control", "defect") or key in expected:
            raise ValueError(f"Invalid or duplicate case: {key}")
        expected[key] = variant == "defect"
    pairs = {key.rsplit("-", 1)[0] for key in expected}
    if not pairs or len(expected) != 2 * len(pairs):
        raise ValueError("Each pair requires one control and one defect")
    if not isinstance(decisions, dict) or decisions.keys() - expected.keys():
        raise ValueError("Expected a mapping of known case IDs")
    result = {key: [] for key in ("TP", "FN", "TN", "FP", "unrated")}
    for key, defect in expected.items():
        found = decisions.get(key)
        if found is None:
            bucket = "unrated"
        elif not isinstance(found, bool):
            raise ValueError(f"Expected boolean or null for {key}")
        elif defect:
            bucket = "TP" if found else "FN"
        else:
            bucket = "FP" if found else "TN"
        result[bucket].append(key)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("decisions", type=Path)
    args = parser.parse_args()
    try:
        result = score(*(json.loads(p.read_text(encoding="utf-8"))
                         for p in (args.cases, args.decisions)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps({"counts": {k: len(v) for k, v in result.items()},
                      "cases": result}, indent=2))
    return 2 if result["unrated"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
