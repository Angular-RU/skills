import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"
sys.path.insert(0, str(SCRIPTS))
import learn
import memory
sys.path.pop(0)


class LocalModel:
    """Transport substitute only. Real Harness² creates the stages and contexts."""
    def __init__(self):
        self.editor = []
        self.classifications = []

    def __call__(self, job, data):
        if "observations" in data:
            self.editor.append(data)
            return {"lesson": "Check the actual invariant?"}
        self.classifications.append(data)
        case = learn.CASES["angular"]["role"]
        return {"violation": bool(data["hypotheses"]) and data["example"] in (case[1], case[3]),
                "reason": "Synthetic response"}


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(memory.SCHEMA)
        self.model = LocalModel()

    def test_bad_output(self):
        for result in ({"violation": 1, "reason": "x"}, {"violation": True}, {}):
            with self.assertRaises(ValueError):
                learn.classify(lambda *_: result, "test", "example", [])

    def test_transport(self):
        with patch("learn.http.client.HTTPConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"done":true,"response":"{}"}'
            self.assertEqual(learn.Ollama("local:7b")("job", {}), {})
            conn.assert_called_once_with("127.0.0.1", 11434, timeout=90)
            response.status = 302
            with self.assertRaises(ValueError):
                learn.Ollama("local:7b")("job", {})
        for model in ("cloud", "name:cloud", "http://example.org"):
            with self.assertRaises(ValueError):
                learn.Ollama(model)

    def test_opt_in_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "memory.sqlite3"
            args = learn.argparse.Namespace(action="run", domain="angular", topic="role",
                                            candidate=None, rounds=1)
            self.assertFalse(learn.dispatch(self.db, args, path)["automatic"])
            args.action, args.model = "on", "local"
            self.assertTrue(learn.dispatch(self.db, args, path)["automatic"])
            args.action = "off"
            self.assertFalse(learn.dispatch(self.db, args, path)["automatic"])

    @patch("learn.refine", return_value="Verify the outcome?")
    def test_no_gain_regression_or_error_never_activates(self, _):
        for fn in (lambda *a: {"violation": True, "reason": "false alarm"},
                   lambda *a: {"violation": False, "reason": "missed"}):
            self.assertEqual(learn.train(self.db, "angular", "role", fn, 1)["status"], "rejected")
        self.assertEqual(learn.train(self.db, "angular", "role", self.model, 1)["status"], "active")
        self.assertEqual(learn.train(self.db, "angular", "role", self.model, 1)["status"], "no-gain")
        with self.assertRaises(ValueError):
            learn.train(self.db, "angular", "role", lambda *_: {}, 1)
        self.assertEqual(len(memory.recall(self.db, "angular")), 1)

    @patch("learn.refine", return_value="Question?")
    def test_atomicity(self, _):
        with patch("memory.probe", side_effect=ValueError("conflict")):
            with self.assertRaises(ValueError):
                learn.train(self.db, "angular", "role", self.model, 1)
        self.assertEqual(memory.recall(self.db, "angular", all_states=True), [])

    @unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
    def test_recursion(self):
        candidate = memory.propose(self.db, "angular",
                                   dict(cue="role", lesson="Inspect the role?", evidence="test"))
        self.db.commit()
        result = learn.train(self.db, "angular", "role", self.model, 2, candidate["id"])
        self.assertEqual(result["status"], "active")
        self.assertEqual(len(self.model.editor), 6)
        self.assertTrue(all(x["seed"] is None for x in self.model.editor))
        self.assertTrue(any("pool/inv1/rollout.md" in x["observations"] for x in self.model.editor))
        for hidden in learn.CASES["angular"]["role"][3:]:
            self.assertNotIn(hidden, json.dumps(self.model.editor))
        self.assertEqual(len(memory.recall(self.db, "angular")), 1)
        self.assertFalse(memory.recall(self.db, "csharp"))

    @patch("learn.refine", return_value="Check role?")
    def test_opt_out_during_run(self, _):
        with self.assertRaises(ValueError):
            learn.train(self.db, "angular", "role", self.model, 1, still_enabled=lambda: False)
        self.assertEqual(memory.recall(self.db, "angular", all_states=True), [])

    @unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
    def test_message_recursion(self):
        for topic, case in learn.CASES["messages"].items():
            def model(job, data):
                if "observations" in data:
                    self.assertIsNone(data["seed"])
                    for hidden in case[3:]:
                        self.assertNotIn(hidden, str(data))
                    return {"lesson": f"Does the reply fit {topic}?"}
                return {"violation": bool(data["hypotheses"]) and data["example"] in
                        (case[1], case[3]), "reason": "Synthetic response"}

            result = learn.train(self.db, "messages", topic, model, 1)
            self.assertEqual(result["status"], "active")
            rows = memory.recall(self.db, "messages", topics=[topic])
            self.assertEqual([row["id"] for row in rows], [result["id"]])

    def test_fixture_controls(self):
        self.assertEqual(set(memory.STYLE_TOPICS), set(learn.CASES["messages"]))
        topics = [topic for group in learn.CASES.values() for topic in group]
        self.assertEqual(set(topics), set(learn.CONTROLS))
        for group in learn.CASES.values():
            for topic, case in group.items():
                self.assertEqual(len(set((*case, learn.CONTROLS[topic]))), 6)

    def test_project_memory_stays_out_of_inference(self):
        for state in ("candidate", "active"):
            self.db.execute("INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES(?,?,?,?,?)",
                            ("angular", "local", "private " + state, "local", state))
        self.db.commit()
        with patch("learn.refine", return_value="Check data freshness?") as refine:
            learn.train(self.db, "angular", "role", self.model, 1, candidate=1)
        self.assertNotIn("private", str(refine.call_args))
        self.assertNotIn("private", str(self.model.classifications))
