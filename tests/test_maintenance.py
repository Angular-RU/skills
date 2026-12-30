from pathlib import Path
import plistlib
import sqlite3
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import maintenance as m
import memory
sys.path.pop(0)


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(memory.SCHEMA)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executemany("""INSERT INTO lessons(domain,cue,lesson,source,state,evidence)
                              VALUES(?,?,?,?,?,'fixture')""", [
            ("angular","a","Check role","model","active"),
            ("angular","a","Check role.","model","active"),
            ("angular","b","Check role","model","active"),
            ("angular","a","check role","user","active"),
            ("csharp","a","Check role","model","active"),
            ("angular","a","Do not check role","model","active")])
        self.db.commit()

    def test_weekly_scope_and_undo(self):
        with patch("policy.day",return_value="2026-12-01"):
            self.assertEqual(m.weekly(self.db)["duplicates"],1)
            self.assertEqual(m.aliases(self.db),{2:1})
            self.assertEqual(len(memory.recall(self.db,"angular")),4)
            self.assertEqual(len(memory.recall(self.db,"angular",all_states=True)),5)
            m.separate(self.db,2)
        with patch("policy.day",return_value="2026-12-07"):
            self.assertEqual(m.weekly(self.db)["status"],"not-due")
        with patch("policy.day",return_value="2026-12-08"):
            self.assertEqual(m.weekly(self.db)["duplicates"],0)
            self.assertEqual(len(memory.recall(self.db,"angular")),5)

    def test_feedback_and_failed_primary(self):
        self.db.execute("CREATE TABLE rule_use(lesson_id,rating,critic)")
        self.db.executemany("INSERT INTO rule_use VALUES(?,?,?)",[
            (1,"harmful","helpful"),(2,None,"helpful"),(3,None,"uncertain"),(4,"neutral",None)])
        scores=m.trust(self.db)
        self.assertEqual(scores[1],{"score":33.3,"votes":1})
        self.assertEqual(scores[2]["score"],60)
        self.assertNotIn(3,scores)
        self.assertEqual(scores[4]["score"],50)
        m.weekly(self.db)
        self.assertEqual(m.aliases(self.db),{1:2})
        self.db.execute("UPDATE lessons SET state='paused' WHERE id=2")
        self.assertEqual(m.aliases(self.db),{})
        self.assertIn(1,[r["id"] for r in memory.recall(self.db,"angular")])

    def test_rollback_and_retry(self):
        with self.assertRaises(ValueError), self.db:
            self.db.execute("BEGIN IMMEDIATE")
            m.weekly(self.db)
            raise ValueError()
        self.assertEqual(m.weekly(self.db)["status"],"done")

    def test_launch_agent(self):
        agent=plistlib.loads(m.launch_agent())
        self.assertEqual(agent["StartCalendarInterval"],{"Weekday":1,"Hour":10,"Minute":0})
        self.assertEqual(agent["ProgramArguments"][-1],"--all-enabled")
        self.assertTrue(Path(agent["ProgramArguments"][2]).is_absolute())

    def test_enabled_projects_only_and_failure_isolated(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder, patch("policy.root",return_value=Path(folder)):
            for key in "abc":
                root = Path(folder) / (key*64)
                root.mkdir()
                path = root / "memory.sqlite3"
                if key=="a":
                    path.write_bytes(b"broken")
                    continue
                other = sqlite3.connect(path)
                self.db.backup(other)
                other.close()
                if key=="b":
                    path.with_suffix(".disabled").touch()
            self.assertEqual([r["status"] for r in m.run_all()],["incomplete","done"])
            self.assertEqual([r["status"] for r in m.run_all()],["incomplete","not-due"])
