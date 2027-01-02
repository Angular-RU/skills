import unittest

from evals.angular.quality_gate import evaluate


def snapshot(statuses, model="qwen", revision="rev", suite="public"):
    return {
        "model": model,
        "revision": revision,
        "suite": suite,
        "tasks": [
            {"task": str(index), "attempts": [{"status": status}]}
            for index, status in enumerate(statuses)
        ],
    }


class QualityGateTest(unittest.TestCase):
    def test_requires_matched_baseline_and_rejects_regression(self):
        baseline = snapshot(["PASS"] * 30)
        candidate = snapshot(["PASS"] * 29 + ["FAIL"])
        result = evaluate(candidate, baseline)
        self.assertEqual(result["calibration"]["status"], "FAIL")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["calibration"]["regressions"]), 1)

    def test_accepts_complete_adjudicated_non_regression(self):
        baseline = snapshot(["PASS"] * 30)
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
        baseline = snapshot(["PASS"] * 30)
        candidate = snapshot(["PASS"] * 30)
        result = evaluate(candidate, baseline)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIn("precision", result["quality"]["missing"])


if __name__ == "__main__":
    unittest.main()
