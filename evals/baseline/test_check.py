import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("baseline", Path(__file__).with_name("check.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class TestBaseline(unittest.TestCase):
    cases = [["First?", "yes", "no", "maybe"], ["Second?", "yes", "maybe", "no"]]

    def test_inventory(self):
        self.assertTrue(gate.contracts())

    def test_loss_to_either_reference_is_blocking(self):
        for reference in ("", "base"):
            def predict(entry, prompt):
                question, options = json.loads(prompt)
                if (entry == reference and question == "First?") or (entry == "new" and question == "Second?"):
                    return next(k for k, value in options.items() if value == "yes")
                return "A"
            self.assertFalse(gate.compare("example", self.cases, "base", "new", predict)[0])

    def test_position_only_model_is_not_an_improvement(self):
        self.assertEqual(gate.compare("example", self.cases, "base", "new", lambda *_: "C"), (True, False))
        self.assertEqual(gate.score("x", self.cases, lambda *_: "A"), [1, 1])

    def test_proposal_needs_training_gain_and_holdout_parity(self):
        def predict(entry, prompt):
            q, options = json.loads(prompt)
            if gate.HINT in entry or q == "Second?":
                return next(k for k, v in options.items() if v == "yes")
            return "A"

        def regress(entry, prompt):
            if gate.HINT in entry and "Second?" in prompt:
                return "B"
            return predict(entry, prompt)

        after = gate.proposal("entry", self.cases, "sample", predict)
        self.assertIn(gate.HINT, after)
        self.assertIsNone(gate.proposal(after, self.cases, "sample", predict))
        self.assertIsNone(gate.proposal("entry", self.cases, "sample", regress))
        self.assertIsNone(gate.proposal("entry", self.cases, "sample", lambda *_: "C"))

    def test_incomplete_evidence(self):
        with self.assertRaises(ValueError):
            gate.compare("example", self.cases, "base", "new", lambda *_: "?")


if __name__ == "__main__":
    unittest.main()
