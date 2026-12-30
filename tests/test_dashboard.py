import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import dashboard as d
sys.path.pop(0)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"HOME": temp.name, "USERPROFILE": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(temp.name) / ".review-memory"

    def project(self, char):
        folder = self.root / (char * 64)
        folder.mkdir(parents=True)
        db = sqlite3.connect(folder / "memory.sqlite3")
        self.addCleanup(db.close)
        db.executescript(d.memory.SCHEMA)
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES('angular','x','private','x','active')")
        return db

    def save(self, db, action, **kwargs):
        d.write(db, SimpleNamespace(action=action, **kwargs))

    def test_rating_is_per_application_and_can_be_corrected(self):
        db = self.project("a")
        with self.assertRaises(ValueError):
            self.save(db, "rate", rule=1, event="x", rating="helpful")
        for event in ("x", "x", "y"):
            self.save(db, "use", rule=1, event=event)
        for rating in ("helpful", "harmful"):
            self.save(db, "rate", rule=1, event="x", rating=rating)
        rule = d.collect()["projects"][0]["rules"][0]
        self.assertEqual([rule[k] for k in ("uses","unrated","helpful","harmful")], [2,1,0,1])
        with db:
            db.execute("DELETE FROM lessons")
        self.assertEqual(db.execute("SELECT count(*) FROM rule_use").fetchone()[0], 0)

    def test_no_estimation_and_weighted_savings(self):
        a, b = self.project("a"), self.project("b")
        self.assertIsNone(d.collect()["saved_tokens"])
        for db, baseline, assisted in ((a, 100, 200), (b, 900, 600), (b, 900, 600)):
            self.save(db, "pair", event="sample", baseline=baseline, assisted=assisted, matched=True)
        result = d.collect()
        self.assertEqual((result["pairs"],result["saved_tokens"],result["saved_pct"]), (2,200,20))
        for matched in (False, True):
            with self.assertRaises(ValueError):
                self.save(a, "pair", event="sample", baseline=200, assisted=150, matched=matched)

    def test_empty_and_private(self):
        self.assertIn("Нет доступных", d.render(d.collect()))
        self.assertFalse(self.root.exists())
        db = self.project("a")
        with db:
            db.execute("UPDATE lessons SET domain='<script>'")
        html = d.render(d.collect())
        self.assertNotIn("private", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_disabled_symlink_and_corrupt_projects(self):
        self.project("a")
        (self.root / ("a"*64) / "memory.disabled").touch()
        (self.root / ("b"*64)).symlink_to(self.root / ("a"*64))
        other = self.root / ("c"*64)
        other.mkdir()
        (other / "memory.sqlite3").write_bytes(b"broken")
        self.assertEqual(d.collect()["projects"], [])
        self.assertEqual(d.collect()["unavailable"], 1)
