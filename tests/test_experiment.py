from argparse import Namespace
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import experiment
import memory
import weekly
import weekly_view
sys.path.pop(0)


class ExperimentTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.window = ("2026-12-01", "2026-12-08")

    def test_budget(self):
        for files, checks, expected in [(0,0,512), (1,2,256), (3,1,768), (10,0,1024), (0,6,1024)]:
            args = Namespace(files=files, checks=checks, action="recall")
            self.assertEqual(memory.rule_budget(args), expected)
            args.token_budget = 99
            self.assertEqual(memory.rule_budget(args), 99)
        self.assertEqual(memory.rule_budget(Namespace(action="message-context")), 256)

    @patch("policy.day", return_value="2026-12-01")
    def test_paired_results(self, day):
        for i in range(7):
            event = str(i)
            with patch("experiment.randbelow", return_value=i % 2):
                order = experiment.start(self.db, "suite", event)
            self.assertEqual(order, experiment.start(self.db, "suite", event))
            pair = {k: [True, v == "memory" or i == 6] for k, v in order.items()}
            experiment.score(self.db, "suite", event, pair)
            experiment.score(self.db, "suite", event, pair)
        experiment.start(self.db, "suite", "pending")
        result = weekly.summary(self.db, self.window)["ab"]["suite"]
        self.assertEqual((result["pairs"], result["wins"], result["losses"]), (7,6,0))
        self.assertEqual(result["p"], 0.03125)
        self.assertEqual(result["delta_pp"], 85.71)
        with self.assertRaises(ValueError):
            experiment.score(self.db, "suite", "6", {"A":[False], "B":[True]})
        for bad in ({"A":[1], "B":[True]}, {"A":[True], "B":[]}, {"A":[True]}):
            with self.assertRaises(ValueError):
                experiment.score(self.db, "suite", "pending", bad)
        day.return_value = self.window[1]
        experiment.score(self.db, "suite", "pending", {"A":[True], "B":[True]})
        self.assertEqual(experiment.summarize(self.db, self.window)["suite"], result)

    def test_html(self):
        row = dict(day=self.window[0], domain="angular", id=1, lesson="<script>alert(1)</script>")
        data = dict(project="test", status="done", active_rules=[row],
                    daily={self.window[0]: dict(incomplete=1)})
        html = weekly_view.render(self.window, [data])
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("default-src 'none'", html)
        self.assertIn("Нет оцененных пар", html)
        self.assertNotIn('max="0"', html)
