"""Keep the user-visible receipt in every independently installed skill."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HarnessReceiptTests(unittest.TestCase):
    def test_every_entry_point_has_the_same_receipt(self):
        files = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertTrue(files)
        marker = "## Статус Harness²"
        contracts = set()
        for path in files:
            with self.subTest(skill=path.parent.name):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(text.count(marker), 1)
                contract = text.split(marker)[1].split("\n## ")[0].strip()
                contracts.add(contract)
                for token in ("Harness² ·", "results[].status", "active", "no-gain", "rejected",
                              "already-reviewed", "already-attempted", "in-progress", "retry-later",
                              "daily-limit", "training_status=INCOMPLETE", "нет подтверждения",
                              "не запускался", "Вложенные навыки", "вне черновиков",
                              "Не запускай модель", "usage.total_tokens", "accepted_rule", "cumulative"):
                    self.assertIn(token, contract)
        self.assertEqual(len(contracts), 1)
