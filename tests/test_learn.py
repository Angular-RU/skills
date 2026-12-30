import importlib.util
import json
import os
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
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, {"HOME": home.name, "USERPROFILE": home.name})
        env.start()
        self.addCleanup(env.stop)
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

    def test_off_refuses_symlinked_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "memory.sqlite3"
            unrelated = Path(d) / "unrelated"
            unrelated.write_text("unchanged")
            path.with_suffix(".model").symlink_to(unrelated)
            with self.assertRaises(ValueError):
                learn.dispatch(self.db, learn.argparse.Namespace(action="off"), path)
            self.assertTrue(path.with_suffix(".model").is_symlink())
            self.assertEqual(unrelated.read_text(), "unchanged")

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
        accepted = learn.train(self.db, "angular", "role", self.model, 1)
        self.assertEqual(accepted["status"], "active")
        self.assertEqual(accepted["accepted_rule"], "Verify the outcome?")
        repeat = learn.train(self.db, "angular", "role", self.model, 1)
        self.assertEqual(repeat["status"], "no-gain")
        self.assertNotIn("accepted_rule", repeat)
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

    def test_fixture_controls(self):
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

    def test_message_topics_and_private_feedback_are_separate(self):
        self.assertEqual(set(learn.CASES["message"]), set(memory.MESSAGE_TOPICS))
        memory.message_feedback(self.db, "ru-colleague", "message-tone",
                                {"lesson": "Private style example never goes to the provider"})
        self.db.commit()
        case = learn.CASES["message"]["message-tone"]
        sent = []

        def model(job, data):
            sent.append(data)
            return {"violation": bool(data["hypotheses"]) and data["example"] in (case[1], case[3]),
                    "reason": "Synthetic response"}

        with patch("learn.refine", return_value="Skip ceremonial openings on simple replies") as refine:
            result = learn.train(self.db, "message", "message-tone", model, 1)
        self.assertEqual(result["status"], "active")
        self.assertNotIn("Private style example", str(refine.call_args) + str(sent))
        self.assertEqual(len(memory.message_context(self.db, "ru-colleague")["preferences"]), 1)
        self.assertEqual(len(memory.message_context(self.db, "ru-colleague")["lessons"]), 1)
        self.assertEqual(memory.recall(self.db, "engineering"), [])

    def test_message_brief_training_preserves_required_reason(self):
        scope, topic = "ru-colleague", "message-brief"
        case = learn.CASES["message"][topic]
        memory.message_feedback(self.db, scope, topic, {"lesson": "Only answer the question"})
        self.db.commit()

        def model(job, data):
            return {"violation": bool(data["hypotheses"]) and data["example"] in (case[1], case[3]),
                    "reason": "Synthetic response"}

        with patch("learn.refine", return_value="Answer briefly while retaining the requested reason"):
            result = learn.train(self.db, "message", topic, model, 1)
        self.assertEqual(result["status"], "active")
        self.assertEqual([row["id"] for row in memory.message_context(self.db, scope)["lessons"]],
                         [result["id"]])
        self.assertEqual(memory.message_context(self.db, "ru-oss")["lessons"], [])

    @unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
    def test_message_real_harness_recursion(self):
        case = learn.CASES["message"]["message-tone"]
        seen = []

        def model(job, data):
            seen.append(data)
            if "observations" in data:
                return {"lesson": "Answer directly without ceremonial status reporting"}
            return {"violation": bool(data["hypotheses"]) and data["example"] in (case[1], case[3]),
                    "reason": "Synthetic response"}

        memory.message_feedback(self.db, "ru-colleague", "message-tone", {"lesson": "Private correction"})
        self.db.commit()
        result = learn.train(self.db, "message", "message-tone", model, 1)
        self.assertEqual(result["status"], "active")
        editors = [data for data in seen if "observations" in data]
        self.assertTrue(editors)
        self.assertTrue(all("Private correction" not in str(data) for data in seen))
        self.assertTrue(all(case[3] not in str(data) for data in editors))
