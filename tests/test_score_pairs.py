import json
import unittest
from pathlib import Path

from evals.score_pairs import score


class ScorePairsTests(unittest.TestCase):
    cases = [{"id": "x-defect"}, {"id": "x-control"}]

    def test_correct(self):
        result = score(self.cases, {"x-defect": True, "x-control": False})
        self.assertEqual(result["TP"], ["x-defect"])
        self.assertEqual(result["TN"], ["x-control"])

    def test_errors(self):
        result = score(self.cases, {"x-defect": False, "x-control": True})
        self.assertEqual(result["FN"], ["x-defect"])
        self.assertEqual(result["FP"], ["x-control"])

    def test_unrated(self):
        result = score(self.cases, {"x-control": None})
        self.assertEqual(result["unrated"], ["x-defect", "x-control"])

    def test_bad_input(self):
        for cases, decisions in [
            (self.cases, {"x-defect": 1}),
            (self.cases, {"typo": False}),
            (self.cases[:1], {}),
            (self.cases * 2, {}),
            ([], {}),
        ]:
            with self.assertRaises(ValueError):
                score(cases, decisions)

    def test_manifest(self):
        path = Path(__file__).resolve().parents[1] / "evals" / "review-pairs.json"
        cases = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(score(cases, {})["unrated"]), len(cases))
