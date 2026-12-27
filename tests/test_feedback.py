import os
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import feedback
import learn
import memory
import providers
sys.path.pop(0)


class ProvidersTest(unittest.TestCase):
    def test_existing_settings(self):
        self.assertIsInstance(learn.provider_for("local:7b"), learn.Ollama)
        with self.assertRaises(ValueError):
            learn.provider_for('{"provider":"shell","model":"xx"}')

    @patch("providers.shutil.which", return_value="/usr/bin/example")
    @patch("providers.subprocess.run")
    @patch.dict(os.environ, {"REVIEW_MODEL_CLI": "/usr/bin/example", "PROJECT_DATA": "private"})
    def test_claude_variants(self, run, which):
        run.return_value.returncode = 0
        run.return_value.stdout = json.dumps(dict(is_error=False, subtype="success",
                                                  result='{"violation":false}'))
        for backend, model in (("custom", "example/model"), ("claude", "sonnet")):
            agent = providers.ClaudeCode(backend, model)
            self.assertFalse(agent("test", {"example": "not-in-argv"})["violation"])
            if backend == "claude":
                which.assert_called_with(backend)
            self.assertNotIn("PROJECT_DATA", run.call_args.kwargs["env"])
            command = run.call_args.args[0]
            self.assertIn(model, command)
            self.assertNotIn("not-in-argv", str(command))
            self.assertEqual(command[command.index("--tools") + 1], "")
            self.assertIn("--strict-mcp-config", command)
            self.assertNotIn("shell", run.call_args.kwargs)
            self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())
        run.return_value.returncode = 1
        with self.assertRaises(ValueError):
            agent("test", {})
        run.return_value.returncode = 0
        run.return_value.stdout = '{"is_error":true}'
        with self.assertRaises(ValueError):
            agent("test", {})


class FeedbackTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(memory.SCHEMA + feedback.TABLES)
        self.src = feedback.Source("github", None, "org/example", "me")
        self.start = feedback.stamp("2020-01-01T00:00:00Z")
        self.now = feedback.utcnow().isoformat()
        self.item = dict(state="closed", updated_at=self.now, closed_at=self.now,
                         user={"login": "ME"}, number=34)
        self.note = dict(user={"login": "peer"}, body="проверь кеш PRIVATE_TEXT")

    @patch("feedback.subprocess.run")
    def test_get_only_pagination(self, run):
        run.return_value.stdout = json.dumps([self.note] * 100)
        it = self.src.pages("issues/34/comments")
        for _ in range(100):
            next(it)
        run.return_value.stdout = "[]"
        self.assertEqual(list(it), [])
        self.assertEqual(run.call_args.args[0], ["gh", "api", "--hostname", "github.com",
                         "--method", "GET", "repos/org/example/issues/34/comments?per_page=100&page=2"])

    def test_github_and_dedup(self):
        def pages(url):
            if url.startswith("pulls?"):
                return [self.item, dict(self.item, number=12, user={"login": "other"})]
            return [self.note, dict(user={"login": "me"}, body="finally"),
                    dict(user={"login": "ci[bot]"}, body="routerLink"),
                    dict(self.note, body="> assert"), dict(self.note, state="DISMISSED", body="port")]
        with patch.object(self.src, "pages", side_effect=pages):
            self.assertEqual(feedback.collect(self.db, self.src, self.start), 1)
            self.assertEqual(feedback.collect(self.db, self.src, self.start), 0)
        self.assertNotIn("PRIVATE_TEXT", str(list(self.db.iterdump())))
        with patch("feedback.learn.dispatch", return_value={"results": [{"status": "active"}]}) as fn:
            self.assertEqual(feedback.process(self.db, self.src, Path("."), 2),
                             [{"topic": "cache", "status": "active"}])
            self.assertNotIn("PRIVATE_TEXT", str(fn.call_args))
            self.assertFalse(feedback.process(self.db, self.src, Path("."), 2))
            fn.assert_called_once()

    def test_gitlab(self):
        src = feedback.Source("gitlab", "gitlab.example", "team/sub/project", "me")
        self.assertEqual(src.base, "projects/team%2Fsub%2Fproject")
        item = dict(state="merged", updated_at=self.now, merged_at=self.now,
                    author={"username": "me"}, iid=4)
        note = dict(author={"username": "peer"}, body="Нужен finally")
        with patch.object(src, "pages", side_effect=[[item], [{"notes": [
                note, dict(note, system=True, body="кеш"), dict(note, body="assert",
                author={"username": "me"})]}]]):
            self.assertEqual(feedback.collect(self.db, src, self.start), 1)
        self.assertEqual(self.db.execute("SELECT topic FROM feedback").fetchone()[0], "cleanup")

    def test_failure_does_not_skip(self):
        with patch.object(self.src, "requests", return_value=[8]), patch.object(
                self.src, "topics", side_effect=OSError):
            with self.assertRaises(OSError):
                feedback.collect(self.db, self.src, self.start)
        with patch.object(self.src, "requests", return_value=[8]), patch.object(
                self.src, "topics", return_value={"role"}):
            feedback.collect(self.db, self.src, self.start)
        with patch("feedback.learn.dispatch", side_effect=ValueError):
            with self.assertRaises(ValueError):
                feedback.process(self.db, self.src, Path("."), 1)
        self.assertEqual(self.db.execute("SELECT status FROM feedback").fetchone()[0], "pending")

    def test_retry_and_contention_keep_feedback_pending(self):
        with patch.object(self.src, "requests", return_value=[8]), patch.object(
                self.src, "topics", return_value={"role"}):
            feedback.collect(self.db, self.src, self.start)
        for status in ("daily-limit", "retry-later", "in-progress", "candidate"):
            with self.subTest(status=status), patch(
                    "feedback.learn.dispatch", return_value={"results": [{"status": status}]}):
                self.assertEqual(feedback.process(self.db, self.src, Path("."), 1), [])
                self.assertEqual(self.db.execute("SELECT status FROM feedback").fetchone()[0], "pending")
        with patch("feedback.learn.dispatch", return_value={"results": [{"status": "already-attempted"}]}):
            self.assertEqual(feedback.process(self.db, self.src, Path("."), 1),
                             [{"topic": "role", "status": "already-attempted"}])
            self.assertEqual(self.db.execute("SELECT status FROM feedback").fetchone()[0], "already-attempted")

    @unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
    def test_end_to_end(self):
        def reply(command, **kwargs):
            payload = json.loads(kwargs["input"])
            self.assertNotIn("PRIVATE_TEXT", str(payload))
            if "observations" in payload:
                self.assertEqual(payload["seed"], feedback.RULES["cache"][1])
                answer = dict(lesson="Check disabled configuration?")
            else:
                case = learn.CASES["csharp"]["cache"]
                answer = dict(violation=bool(payload["hypotheses"]) and
                              payload["example"] in (case[1], case[3]), reason="scripted")
            return feedback.subprocess.CompletedProcess(command, 0,
                json.dumps(dict(subtype="success", is_error=False, result=json.dumps(answer))))

        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"HOME": d, "USERPROFILE": d}):
            path = Path(d) / "memory.sqlite3"
            args = feedback.argparse.Namespace(action="on", provider="custom",
                                               model="example/model")
            learn.dispatch(self.db, args, path)
            with patch.object(self.src, "pages", side_effect=[[self.item], [], [self.note], []]):
                feedback.collect(self.db, self.src, self.start)
            with patch.dict(os.environ, {"REVIEW_MODEL_CLI": "/bin/example"}), patch(
                    "providers.subprocess.run", side_effect=reply):
                feedback.process(self.db, self.src, path, 1)
            self.assertEqual(len(memory.recall(self.db, "csharp")), 1)
