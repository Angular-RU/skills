import unittest
from unittest.mock import patch

from evals.angular import regression


class RegressionTest(unittest.TestCase):
    def test_lost_pass_or_compilation_is_not_offset_by_other_gains(self):
        task = {"id": "sample", "request": "fix", "candidates": ["a", "b", "c"]}
        for first, second, field in [("PASS", "FAIL", "passed"), ("FAIL", "TYPE_ERROR", "compiled"),
                                      ("TYPE_ERROR", "BLOCKED", "Incomplete")]:
            with self.subTest(field=field), patch.object(regression.repair, "solve",
                    side_effect=[{"status": first}, {"status": second}, {"status": "INVALID"}]):
                with self.assertRaisesRegex((ValueError, RuntimeError), field):
                    regression.check([task], "a", "b", lambda *_: ("invalid", {}), "image")

    def test_selection_regression_and_positive_control(self):
        base = dict(selection=2, compiled=0, passed=0)
        for score in (1, 2, 3):
            candidate = dict(selection=score, compiled=1, passed=1)
            with patch.object(regression, "measure", side_effect=[base, candidate, base]):
                if score < 2:
                    with self.assertRaisesRegex(ValueError, "selection"):
                        regression.check([dict(id="case")], "a", "b", None, None)
                else:
                    regression.check([dict(id="case")], "a", "b", None, None)

    def test_selection_outage_is_not_a_model_loss(self):
        task = {"id": "sample", "request": "fix", "candidates": ["a", "b", "c"]}
        with self.assertRaisesRegex(RuntimeError, "Missing selection"):
            regression.measure(task, "a", lambda *_: (_ for _ in ()).throw(OSError()), None)

    def test_candidate_must_also_match_no_skill_on_each_task(self):
        low = dict(selection=1, compiled=0, passed=0)
        high = dict(selection=3, compiled=1, passed=1)
        with patch.object(regression, "measure", side_effect=[low, low, high, low, high, low]) as measure:
            with self.assertRaisesRegex(ValueError, "lost selection vs no-skill") as error:
                regression.check([{"id": "lost"}, {"id": "gain"}], "old", "new", None, None)
            self.assertIn("lost compiled vs no-skill", str(error.exception))
            self.assertIn("lost passed vs no-skill", str(error.exception))
            self.assertEqual([c.args[1] for c in measure.call_args_list], ["old", "new", ""] * 2)

    def test_missing_no_skill_evidence_blocks_merge(self):
        score = dict(selection=3, compiled=1, passed=1)
        with patch.object(regression, "measure", side_effect=[score, score, RuntimeError("offline")]):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                regression.check([{"id": "one"}], "old", "new", None, None)

    def test_each_option_occupies_every_position_once_per_arm(self):
        task = dict(id="sample", request="fix", candidates=["x", "y", "z"])
        arms = {"before": "a", "after": "b", "baseline": ""}
        rows = list(regression.plan([task], arms, 3, balanced=True))
        for arm in arms:
            group = [(row, answer) for row, _, answer in rows if row["arm"] == arm]
            self.assertEqual(sorted(answer for _, answer in group), list("ABC"))
            self.assertEqual(len({row["prompt_sha"] for row, _ in group}), 3)
        self.assertEqual(len({row["prompt_sha"] for row, _, _ in rows}), 3)
