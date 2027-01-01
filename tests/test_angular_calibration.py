import unittest

from evals.angular.calibration import compare


def snapshot(model="qwen", revision="rev", suite="angular-40", statuses=None):
    statuses = statuses or ["PASS"] * 30
    return {
        "model": model,
        "revision": revision,
        "suite": suite,
        "tasks": [
            {"task": str(index), "attempts": [{"status": status}]}
            for index, status in enumerate(statuses)
        ],
    }


class CalibrationTest(unittest.TestCase):
    def test_matched_snapshots_report_improvements_and_regressions(self):
        baseline = snapshot(statuses=["FAIL"] + ["PASS"] * 29)
        candidate = snapshot(statuses=["PASS"] + ["TYPE_ERROR"] + ["PASS"] * 28)

        result = compare(candidate, baseline)

        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["improvements"], [
            {"task": "0", "candidate": "PASS", "baseline": "FAIL", "delta": 1},
        ])
        self.assertEqual(result["regressions"], [
            {"task": "1", "candidate": "TYPE_ERROR", "baseline": "PASS", "delta": -2},
        ])

    def test_equal_or_better_candidate_passes(self):
        baseline = snapshot(statuses=["TYPE_ERROR"] + ["PASS"] * 29)
        candidate = snapshot(statuses=["FAIL"] + ["PASS"] * 29)

        result = compare(candidate, baseline)

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["candidate_compiled"], 30)

    def test_current_suite_requires_all_fifty_results(self):
        current = snapshot(suite="angular-50", statuses=["PASS"] * 50)
        self.assertEqual(compare(current, current)["candidate_compiled"], 50)
        with self.assertRaisesRegex(ValueError, "unique public tasks"):
            compare(current, snapshot(suite="angular-50", statuses=["PASS"] * 49))

    def test_mismatched_identity_and_coverage_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "not matched"):
            compare(snapshot(model="a"), snapshot(model="b"))
        with self.assertRaisesRegex(ValueError, "unique public tasks"):
            compare(snapshot(), snapshot(statuses=["PASS"] * 29))

    def test_controlled_or_incomplete_outcomes_are_not_calibration(self):
        blocked = snapshot(statuses=["TIMEOUT"] + ["PASS"] * 29)
        with self.assertRaises(ValueError):
            compare(blocked, snapshot())


if __name__ == "__main__":
    unittest.main()
