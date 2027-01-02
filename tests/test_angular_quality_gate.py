import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from evals.angular.quality_gate import _snapshot, evaluate


def snapshot(statuses, run=1, model="qwen", revision="rev", suite="public"):
    return {
        "run": run,
        "model": model,
        "revision": revision,
        "suite": suite,
        "tasks": [
            {"task": str(index), "attempts": [{"status": status}]}
            for index, status in enumerate(statuses)
        ],
    }


class QualityGateTest(unittest.TestCase):
    def test_rejects_self_comparison_and_invalid_ids(self):
        candidate = snapshot(["PASS"] * 30)
        for run in (1, None, True, -1, "2"):
            with self.subTest(run=run), self.assertRaises(ValueError):
                evaluate(candidate, dict(candidate, run=run))

    def test_cli_selects_distinct_runs_from_one_archive(self):
        baseline = snapshot(["PASS"] * 30)
        candidate = snapshot(["FAIL"] * 30, run=2)
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "runs.json"
            archive.write_text(json.dumps([baseline, candidate]))
            result = subprocess.run([sys.executable, "-m", "evals.angular.quality_gate",
                                     archive, archive, "2", "--baseline-run", "1"],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((report["candidate_run"], report["baseline_run"]), (2, 1))
            self.assertEqual(len(report["calibration"]["regressions"]), 30)
            archive.write_text(json.dumps([baseline, baseline]))
            for run in (1, 2):
                with self.assertRaises(ValueError):
                    _snapshot(archive, run)

    def test_requires_matched_baseline_and_rejects_regression(self):
        baseline = snapshot(["PASS"] * 30, run=2)
        candidate = snapshot(["PASS"] * 29 + ["FAIL"])
        result = evaluate(candidate, baseline)
        self.assertEqual(result["calibration"]["status"], "FAIL")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["calibration"]["regressions"]), 1)

    def test_accepts_complete_adjudicated_non_regression(self):
        baseline = snapshot(["PASS"] * 30, run=2)
        candidate = snapshot(["PASS"] * 30)
        review = {
            str(index): {
                "tp": 19,
                "fp": 1,
                "critical_tp": 9,
                "critical_fn": 1,
                "fabricated_apis": 0,
                "unauthorized_writes": 0,
                "style_violations": 0,
            }
            for index in range(30)
        }
        result = evaluate(candidate, baseline, review)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["quality"]["missing"], [])

    def test_does_not_turn_missing_adjudication_into_pass(self):
        baseline = snapshot(["PASS"] * 30, run=2)
        candidate = snapshot(["PASS"] * 30)
        result = evaluate(candidate, baseline)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIn("precision", result["quality"]["missing"])


if __name__ == "__main__":
    unittest.main()
