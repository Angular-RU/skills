import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import dashboard
import insights
import memory
sys.path.pop(0)


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(memory.SCHEMA)
        self.db.execute("PRAGMA foreign_keys=ON")
        with self.db:
            self.db.executemany("INSERT INTO lessons(domain,cue,lesson,state,evidence) VALUES(?,?,?,?,'fixture')", [
                ("csharp","async","Check cancellation","active"),
                ("csharp","async","Do not check cancellation.","active"),
                ("angular","async","Check cancellation","active"),
                ("angular","sync","Never check cancellation","active"),
                ("angular","async","Never check cancellation","paused"),
                ("message","чат","Пиши кратко","active"),
                ("message","чат","Не пиши кратко","active")])

    def test_conflicts_are_advisory_and_scoped(self):
        self.assertEqual(insights.conflicts(self.db,"csharp"),[dict(positive=[1],negative=[2])])
        self.assertEqual(insights.conflicts(self.db,"angular"),[])
        self.assertEqual(insights.conflicts(self.db,"message"),[dict(positive=[6],negative=[7])])
        self.assertEqual(insights.conflicts(self.db,"message",set()),[])
        self.assertEqual(len(memory.recall(self.db,"csharp")),2)

    def use(self, event, a, b):
        dashboard.write(self.db,SimpleNamespace(action="use", rule=1, event=event, target=1,
                        raw=json.dumps(dict(before=[True,a],after=[False,b]))))

    def test_counts_repeats_and_regressions_once(self):
        for event,a,b in (("a",False,True),("a",False,True),("b",False,False),("c",True,True)):
            self.use(event,a,b)
        self.assertEqual(insights.counts(self.db)[1],insights.rates(3,2,1))
        self.assertEqual(insights.counts(self.db)[1]["relative_drop_pct"],50)
        with self.assertRaises(ValueError):
            self.use("a",True,False)
        with self.assertRaises(ValueError):
            self.use("d",None,False)
        self.assertEqual(self.db.execute("SELECT count(*) FROM rule_use").fetchone()[0],3)
        with self.db:
            self.db.execute("DELETE FROM lessons WHERE id=1")
        self.assertEqual(insights.counts(self.db),{})

    def test_zero_baseline_and_weighted_counts(self):
        self.assertIsNone(insights.rates(2,0,1)["relative_drop_pct"])
        self.assertIsNone(insights.combine([])["drop_pp"])
        self.assertEqual(insights.combine([insights.rates(1,0,1),insights.rates(9,4,1)]),
                         insights.rates(10,4,2))
        self.assertEqual(insights.rates(3,1,2)["relative_drop_pct"],-100)
