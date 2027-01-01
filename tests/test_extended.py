import unittest
from unittest.mock import patch

from evals.angular import compare, paired


class ExtendedTest(unittest.TestCase):
    def test_matched_controls(self):
        skills = dict(zip(paired.ARMS, ("", "official", "local")))
        with self.assertRaises(ValueError):
            compare.extended_skills(skills, "changed")
        with patch.object(compare, "SUPERPOWERS", compare.digest("debug")):
            arms = compare.extended_skills(skills, "debug")
        self.assertEqual(arms["frozen-memory"], "local\n" + compare.PUBLIC_MEMORY)
        tasks = [dict(id=str(i), request=str(i), candidates=list("abc")) for i in range(30)]
        plan = [dict(row, status="PLANNED") for row, _, _ in compare.plan(tasks, arms, 3)]
        rows = [dict(row, model="fake", provider="test", seconds=1, tokens=3,
                     status="FAIL" if row["arm"] == "superpowers" else "PASS") for row in plan]
        report = paired.summarize(plan, rows, extended=True)
        self.assertEqual(report["completed"], 450)
        self.assertEqual(report["angular_ru_vs"]["superpowers"]["wins"], 90)
        self.assertNotIn("arms", paired.summarize(plan, rows[:-1], extended=True))
        with self.assertRaises(ValueError):
            paired.summarize(plan[:270], rows[:270], extended=True)
        with self.assertRaises(ValueError):
            paired.summarize(plan, rows)
