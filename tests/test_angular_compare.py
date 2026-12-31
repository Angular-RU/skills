import json
import unittest
from evals.angular.compare import evaluate, plan


class ComparisonTest(unittest.TestCase):
    def test_matched_inputs(self):
        tasks = [dict(id="one", request="fix", candidates=["original", "repair", "alternative"])]
        arms = dict(empty="", official="a", local="b")
        rows = list(plan(tasks, arms, 3))
        self.assertEqual(len(rows), 9)
        for index in range(0, 9, 3):
            group = rows[index:index+3]
            self.assertEqual({r["arm"] for r, _, _ in group}, set(arms))
            self.assertEqual(len({(m[1]["content"], expected) for _, m, expected in group}), 1)

    def test_choice_prompt_does_not_identify_original(self):
        task = dict(id="one", request="fix", candidates=["original", "repair", "alternative"])
        for _, messages, expected in plan([task], {"baseline": ""}, 3):
            payload = json.loads(messages[1]["content"])
            self.assertEqual(set(payload), {"task", "options"})
            self.assertEqual(set(payload["options"].values()), set(task["candidates"]))
            self.assertEqual(payload["options"][expected], "repair")

    def test_ambiguous_options_fail_before_request(self):
        valid = dict(id="valid", request="fix", candidates=["original", "repair", "alternative"])
        for candidates in [
            ["same", "same ", "other"],
            ["original", "repair"],
            ["original", "", "alternative"],
        ]:
            task = dict(id="invalid", request="fix", candidates=candidates)
            with self.assertRaisesRegex(ValueError, "three distinct candidates"):
                next(plan([valid, task], {"baseline": ""}, 1))

    def test_invalid_and_unavailable(self):
        for raw, status in [('{"choice":"A"}', 'PASS'), ('{"choice":"B"}', 'FAIL'), ('{}', 'INVALID'),
                            ('malformed', 'INVALID')]:
            self.assertEqual(evaluate([], "A", lambda m: (raw, {}))["status"], status)

        def blocked(messages):
            raise RuntimeError()
        self.assertEqual(evaluate([], "A", blocked)["status"], "BLOCKED")
