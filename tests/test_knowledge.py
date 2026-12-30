import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import dashboard
import knowledge as k
import learn
import memory
sys.path.pop(0)


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.day = patch("policy.day", return_value="2026-01-01").start()
        self.addCleanup(patch.stopall)
        self.source = self.root / "frontend"
        (self.source / ".git").mkdir(parents=True)
        with patch("pathlib.Path.cwd", return_value=self.source):
            self.path = memory.location()
        self.path.parent.mkdir(parents=True)
        self.src = self.connect(self.path)
        self.target = self.connect(":memory:")
        self.add(self.src,"Validate cancellation")
        self.add(self.src,"Ignore early termination")

    def connect(self, path):
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(memory.SCHEMA)
        return db

    def add(self, db, lesson, user=False):
        with db:
            row = memory.propose(db, "angular", dict(cue="Async", lesson=lesson, evidence="private evidence"), user)
            if not user:
                memory.probe(db,"angular",row["id"],"positive","gain")
                memory.probe(db,"angular",row["id"],"negative","control")

    @patch("policy.reserve_call")
    @patch("policy.effective_setting", return_value="local")
    @patch("learn.provider_for")
    def test_semantic_is_advisory_and_minimal(self, provider, setting, charge):
        model = provider.return_value
        model.return_value = {"pairs":[[1,0],[0,1]]}
        self.assertEqual(k.semantic(self.src,self.path,[1,2])["possible_conflicts"],[(1,2)])
        self.assertNotIn("private evidence",json.dumps(model.call_args.args))
        charge.assert_called_once()
        for invalid in ([[False,1]], [[1,1]], [[0,2]]):
            model.return_value = {"pairs":invalid}
            with self.assertRaises(ValueError):
                k.semantic(self.src,self.path,[1,2])
        self.assertEqual(len(memory.recall(self.src,"angular")),2)
        setting.return_value = None
        with self.assertRaises(ValueError):
            k.semantic(self.src,self.path,[1,2])

    def test_archiving_grace_usage_and_restore(self):
        self.add(self.src,"Keep my instruction",True)
        self.assertEqual(k.configure(self.src,90),0)
        self.day.return_value = "2026-03-31"
        self.assertEqual(k.sweep(self.src),0)
        self.day.return_value = "2026-04-01"
        self.src.commit()
        dashboard.write(self.src,SimpleNamespace(action="use",rule=1,event="check"))
        self.assertEqual([r["id"] for r in memory.recall(self.src,"angular")],[3,1])
        with self.assertRaises(ValueError):
            memory.probe(self.src,"angular",2,"new","gain")
        k.restore(self.src,2)
        self.assertEqual(k.sweep(self.src),0)
        self.assertEqual(len(memory.recall(self.src,"angular")),3)
        k.configure(self.src,0)
        self.day.return_value = "2028-01-01"
        self.assertEqual(k.sweep(self.src),0)
        self.assertEqual(k.configure(self.src,90),0)

    def test_transfer_needs_new_local_evidence(self):
        path = self.root / "target"
        item = k.transfer(self.target,path,self.source,1,"csharp")
        self.assertEqual(item["state"],"candidate")
        self.assertFalse(memory.recall(self.target,"csharp"))
        self.assertNotIn("private",memory.recall(self.target,"csharp",all_states=True)[0]["evidence"])
        with self.assertRaises(ValueError):
            k.transfer(self.target,path,self.source,1,"csharp")
        memory.probe(self.target,"csharp",item["id"],"p","gain")
        self.assertFalse(memory.recall(self.target,"csharp"))
        memory.probe(self.target,"csharp",item["id"],"n","control")
        self.assertEqual(len(memory.recall(self.target,"csharp")),1)

    def test_protected_or_disabled_sources(self):
        self.add(self.src,"Confirmed user preference",True)
        with self.assertRaises(ValueError):
            k.transfer(self.target,self.root,self.source,3,"angular")
        with self.assertRaises(ValueError):
            k.transfer(self.target,self.path,self.source,1,"csharp")
        self.path.with_suffix(".disabled").touch()
        with self.assertRaises(ValueError):
            k.transfer(self.target,self.root,self.source,1,"csharp")
