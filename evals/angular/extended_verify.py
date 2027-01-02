"""Fail-closed verification for the five-context public comparison.

This module validates provenance and complete coverage around paired.
It never calls a model and never turns fixture controls into model evidence.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from .paired import EXTENDED, summarize

OFFICIAL_SHA256 = "6e8b34fb62518f40b4988f9c4bc037896f73024786d262acf2afa6fca25ca83e"
SUPERPOWERS_SHA256 = "4dde5f76c1be1fa303299b7396dfe628ea91ed46e77287886894192647ef7ea8"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(
    plan: list[dict],
    results: list[dict],
    *,
    revision: str,
    expected_revision: str,
    official: Path,
    superpowers: Path,
) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid measured revision")
    if revision != expected_revision:
        raise ValueError("Measured revision does not match the intended trigger SHA")
    if _digest(official) != OFFICIAL_SHA256:
        raise ValueError("Unexpected official skill revision")
    if _digest(superpowers) != SUPERPOWERS_SHA256:
        raise ValueError("Unexpected Superpowers revision")

    report = summarize(plan, results, extended=True)
    if report["status"] != "COMPLETE":
        raise ValueError("Incomplete five-context measurement")
    if report["planned"] != 450 or report["completed"] != 450:
        raise ValueError("Expected 450 completed observations")
    if report["outcomes"].get("BLOCKED", 0):
        raise ValueError("Blocked observations cannot be ranked")
    if tuple(report["skills"]) != EXTENDED:
        raise ValueError("Unexpected comparison arms")
    expected = {"angular": OFFICIAL_SHA256, "superpowers": SUPERPOWERS_SHA256,
                "baseline": hashlib.sha256(b"").hexdigest()}
    for arm, fingerprint in expected.items():
        if report["skills"][arm] != fingerprint:
            raise ValueError(f"Unexpected measured skill digest for {arm}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--revision-file", type=Path, required=True)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--superpowers", type=Path, required=True)
    args = parser.parse_args()

    plan = [json.loads(line) for line in args.plan.read_text().splitlines() if line.strip()]
    results = [json.loads(line) for line in args.results.read_text().splitlines() if line.strip()]
    revision = args.revision_file.read_text(encoding="utf-8").strip()
    report = verify(
        plan,
        results,
        revision=revision,
        expected_revision=args.expected_sha,
        official=args.official,
        superpowers=args.superpowers,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
