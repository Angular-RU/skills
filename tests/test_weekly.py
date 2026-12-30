import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import maintenance
import memory
import weekly
sys.path.pop(0)


class WeeklyTest(unittest.TestCase):
    def test_selection(self):
        def row(text, score):
            return dict(source="model", lesson=text, trust=dict(score=score))

        short = row("abc", 60)
        cost = (len(json.dumps(short).encode()) + 4) // 3
        long = row("x" * 36, 90)
        self.assertEqual(memory.select_rules([long, short, short], 2 * cost), [short, short])
        self.assertEqual(memory.select_rules([long], 1), [])
        older = row("xyz", 85)
        chosen = memory.select_rules([short] * 6 + [older], 512)
        self.assertEqual(len(chosen), 5)
        self.assertIn(older, chosen)
        self.assertEqual(memory.select_rules([row("x" * 9, 60), short], cost * 2 - 1), [short])

    @patch("policy.day", return_value="2027-01-04")
    def test_window(self, day):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(memory.SCHEMA)
        window = weekly.period()
        self.assertEqual(window, ("2026-12-28", "2027-01-04"))
        self.assertEqual(weekly.summary(db, window)["active_rules"], [])
        db.executescript("""
            INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES
              ('angular','a','check','private','active'),('message','b','secret','private','active'),
              ('angular','c','legacy','private','active');
            CREATE TABLE training_days(day,status,runs);
            INSERT INTO training_days VALUES ('2026-12-27','active',1),('2026-12-28','active',2),
              ('2027-01-04','active',4);
        """)
        day.return_value = window[0]
        weekly.accepted(db, 1)
        weekly.accepted(db, 2)
        day.return_value = window[1]
        weekly.accepted(db, 1)
        report = weekly.summary(db, window)
        self.assertEqual(report["runs"], {"active": 2})
        self.assertEqual(len(report["active_rules"]), 2)
        with tempfile.TemporaryDirectory() as home, patch("policy.root", return_value=Path(home)):
            weekly.publish(window, [report])
            path = Path(home) / "weekly-latest.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("check", path.read_text())
            for value in ("private", "secret", "legacy"):
                self.assertNotIn(value, path.read_text())

    @patch("weekly.sys.platform", "darwin")
    @patch("weekly.subprocess.run")
    def test_install_repeat_remove_and_failure(self, run):
        content = maintenance.launch_agent()
        run.side_effect = [Mock(returncode=n) for n in (1,0,0,0,0,0,1,1)]
        with tempfile.TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)):
            path = Path(home) / "Library/LaunchAgents" / (weekly.LABEL + ".plist")
            self.assertEqual(weekly.schedule(content), "installed")
            self.assertEqual(weekly.schedule(content), "installed")
            self.assertEqual(run.call_count, 4)
            self.assertEqual(weekly.schedule(content, True), "removed")
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                weekly.schedule(content)
            self.assertFalse(path.exists())
            path.write_bytes(b"foreign")
            with self.assertRaises(ValueError):
                weekly.schedule(content)
            self.assertEqual(path.read_bytes(), b"foreign")
