import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import dashboard as d
import rule_critic as critic
sys.path.pop(0)


class CriticTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(d.memory.SCHEMA)
        with self.db:
            self.db.execute("INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES('angular','c','l','e','active')")

    def save(self, event, action="use", rating=None):
        d.write(self.db, SimpleNamespace(action=action, rule=1, event=event, rating=rating))

    def active(self):
        return bool(d.memory.recall(self.db, "angular"))

    def test_three_distinct_losses_pause_restore_and_reset(self):
        for event in ("a","b","b"):
            self.save(event)
            self.save(event,"rate","harmful")
        self.assertTrue(self.active())
        self.save("c")
        self.save("c","rate","harmful")
        self.assertFalse(self.active())
        with self.assertRaises(ValueError):
            d.memory.probe(self.db,"angular",1,"attempt","gain")
        self.save(None,"restore")
        self.save("d")
        self.save("d","rate","harmful")
        self.assertTrue(self.active())

    def test_user_rule_is_protected(self):
        self.db.execute("UPDATE lessons SET source='user'")
        self.db.commit()
        for event in "abc":
            self.save(event)
            self.save(event,"rate","harmful")
        self.assertTrue(self.active())

    @patch("rule_critic.policy.reserve_call")
    def test_blinding_and_conflicts(self, charge):
        for flip in (0,1):
            with patch("rule_critic.secrets.randbits", return_value=flip):
                for before, after, expected in ((True,False,"harmful"),(False,True,"helpful"),(True,True,"neutral")):
                    def judge(job, payload):
                        self.assertEqual(set(payload), {"A","B"})
                        return {"winner": "equal" if before == after else max(payload,key=payload.get)}
                    self.assertEqual(critic.judge(dict(before=[before],after=[after]),judge),expected)
        self.assertEqual(critic.judge(dict(before=[True,False],after=[False,True]),None),"uncertain")
        self.assertEqual(critic.judge(dict(before=[True],after=[False]),lambda *_: {"winner":"equal"}),"uncertain")
        with self.assertRaises(ValueError):
            critic.judge(dict(before=["text"],after=[False]),None)
        self.assertEqual(charge.call_count,7)

    @patch("rule_critic.policy.topic_guard")
    @patch("rule_critic.policy.effective_setting", return_value="local")
    @patch("rule_critic.policy.reserve_call")
    @patch("rule_critic.learn.provider_for")
    def test_critic_dedup_and_manual_priority(self, factory, charge, config, guard):
        guard.return_value.__enter__.return_value=True
        factory.return_value=lambda job,payload: {"winner":max(payload,key=payload.get)}
        raw=json.dumps(dict(before=[True],after=[False]))
        for event in "abcd":
            self.save(event)
            for _ in range(2):
                self.assertEqual(critic.assess(self.db,None,1,event,raw),"harmful")
            if event=="b":
                self.save(event,"rate","helpful")
        self.assertEqual(charge.call_count,4)
        self.assertTrue(self.active())
        self.save("e")
        critic.assess(self.db,None,1,"e",raw)
        self.assertFalse(self.active())

    def test_daily_chart_without_backfill(self):
        usage=d.training_stats.Usage()
        with patch("policy.day",return_value="2026-12-29"):
            for status in ("active","rejected",None):
                d.training_stats.record(self.db,"angular","role",status,usage)
        with patch("policy.day",return_value="2026-12-30"):
            d.training_stats.record(self.db,"angular","role",None,usage)
        daily={}
        for day,status,runs in d.project(self.db,"demo")["daily"]:
            daily.setdefault(day,dict.fromkeys(d.training_stats.OUTCOMES,0))[status]=runs
        html=d.render(dict(daily=daily,projects=[],saved_pct=None,saved_tokens=None,unavailable=0))
        self.assertIn("50.0%",html)
        self.assertEqual(html.count("<progress"),1)
