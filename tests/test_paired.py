import unittest
from evals.angular.paired import ARMS, summarize


class PairedTest(unittest.TestCase):
    def setUp(self):
        self.plan = [dict(task=str(n), trial=i, arm=arm, skill_sha=arm, prompt_sha=f"{n}-{i}", status="PLANNED")
                     for n in range(30) for i in range(3) for arm in ARMS]
        self.rows = [dict(row, status="PASS" if row["arm"] == ARMS[2] else "INVALID",
                          model="test", provider="fake", seconds=1, tokens=4) for row in self.plan]

    def test_paired(self):
        self.rows[0]["tokens"] = None
        result = summarize(self.plan, self.rows)
        self.assertIsNone(result["arms"]["baseline"]["tokens"])
        self.assertEqual(result["angular_ru_vs"]["angular"]["bootstrap95_pp"], [100,100])
        self.assertEqual(result["angular_ru_vs"]["baseline"]["wins"], 90)

    def test_missing_or_blocked_cannot_rank(self):
        self.rows[0]["status"] = "BLOCKED"
        result = summarize(self.plan,self.rows[:-1])
        self.assertEqual(result["completed"],268)
        self.assertNotIn("arms", result)

    def test_mismatch(self):
        for key in ("model","skill_sha","prompt_sha","trial","seconds","tokens"):
            with self.assertRaises(ValueError):
                summarize(self.plan,[*self.rows[:-1],dict(self.rows[-1], **{key:"other"})])
        with self.assertRaises(ValueError):
            summarize(self.plan,self.rows+self.rows[:1])
