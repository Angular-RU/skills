import unittest
from unittest.mock import patch

from evals.angular import regression


class RegressionTest(unittest.TestCase):
    def test_lost_pass_or_compilation_is_not_offset_by_other_gains(self):
        task = {"id": "sample", "request": "fix", "candidates": ["a", "b", "c"]}
        for first, second, field in [("PASS", "FAIL", "passed"), ("FAIL", "TYPE_ERROR", "compiled"),
                                      ("TYPE_ERROR", "BLOCKED", "Incomplete")]:
            with self.subTest(field=field), patch.object(regression.repair, "solve",
                    side_effect=[{"status": first}, {"status": second}]):
                with self.assertRaisesRegex((ValueError, RuntimeError), field):
                    regression.check([task], "a", "b", lambda *_: ("invalid", {}), "image")

    def test_selection_regression_and_positive_control(self):
        base = dict(selection=2, compiled=0, passed=0)
        for score in (1, 2, 3):
            candidate = dict(selection=score, compiled=1, passed=1)
            with patch.object(regression, "measure", side_effect=[base, candidate]):
                if score < 2:
                    with self.assertRaisesRegex(ValueError, "selection"):
                        regression.check([dict(id="case")], "a", "b", None, None)
                else:
                    regression.check([dict(id="case")], "a", "b", None, None)

    def test_selection_outage_is_not_a_model_loss(self):
        task = {"id": "sample", "request": "fix", "candidates": ["a", "b", "c"]}
        with self.assertRaisesRegex(RuntimeError, "Missing selection"):
            regression.measure(task, "a", lambda *_: (_ for _ in ()).throw(OSError()), None)
