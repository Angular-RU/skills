import json
import unittest

from evals.angular import partition, tune


class TuneTest(unittest.TestCase):
    def setUp(self):
        split = partition.load()
        self.train = set(split["train"])
        self.tasks = [dict(id=k, request=k, candidates=["bad", "good", "wrong"])
                      for k in split["train"] + split["held_out"]]

    def test_training_only_tie_break_and_no_gain(self):
        def complete(messages, limit):
            request = json.loads(messages[1]["content"])
            self.assertIn(request["task"], self.train)
            prompt = messages[0]["content"]
            correct = next(k for k, v in request["options"].items() if v == "good")
            cost = 12 if tune.HINTS["effects"] in prompt else 15
            return json.dumps({"choice": correct if "choices," in prompt else "A"}), {"total_tokens": cost}

        report = tune.screen(self.tasks, "entry", complete)
        self.assertEqual(report["winner"], "effects")
        self.assertEqual(report["correct"]["effects"], 240)
        self.assertEqual(report["tokens"]["effects"], 2880)
        self.assertIsNone(tune.screen(self.tasks, "entry", lambda *_: ('{"choice":"A"}', {"total_tokens": 1}))["proposal"])

    def test_one_baseline_loss_disqualifies_a_large_gain(self):
        def complete(messages, limit):
            request = json.loads(messages[1]["content"])
            first = request["task"] == self.tasks[0]["id"]
            prompt = messages[0]["content"]
            good = prompt.startswith("\n") if first else "choices," in prompt
            choice = next(k for k, v in request["options"].items() if v == "good") if good else "A"
            return json.dumps({"choice": choice}), {"total_tokens": 10}

        self.assertIsNone(tune.screen(self.tasks, "entry", complete)["winner"])

    def test_incomplete_data_cannot_produce_proposal(self):
        with self.assertRaises(ValueError):
            tune.screen(self.tasks[:-1], "entry", None)
        with self.assertRaises(RuntimeError):
            tune.screen(self.tasks, "entry", lambda *_: ("{}", {}))
