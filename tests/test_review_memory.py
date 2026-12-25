import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/review-memory/scripts/memory.py"
RECORD = {"cue": "роль", "lesson": "Сверить ID", "evidence": "Переход между ролями"}
PAIR = {"before": {"a-role-defect": False, "a-role-control": False},
        "after": {"a-role-defect": True, "a-role-control": False}}


class MemoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cwd = self.root / "project"
        (self.cwd / ".git").mkdir(parents=True)

    def cli(self, *args, data=None, fail=False):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.cwd,
            env=dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root)),
            input=json.dumps(data), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2 if fail else 0, result.stderr)
        if not fail:
            return json.loads(result.stdout)

    def seed(self):
        self.cli("enable")
        return self.cli("propose", "angular", data=RECORD)

    def test_disable_refuses_symlinked_state_marker(self):
        self.cli("enable")
        db = next((self.root / ".review-memory").rglob("memory.sqlite3"))
        unrelated = self.root / "unrelated"
        unrelated.write_text("unchanged")
        previous_mtime = unrelated.stat().st_mtime_ns
        db.with_suffix(".disabled").symlink_to(unrelated)
        self.cli("disable", fail=True)
        self.assertEqual(unrelated.read_text(), "unchanged")
        self.assertEqual(unrelated.stat().st_mtime_ns, previous_mtime)

    def test_opt_in(self):
        self.assertFalse(self.cli("recall", "angular")["enabled"])
        self.assertFalse((self.root / ".review-memory").exists())
        self.cli("propose", "angular", data=RECORD, fail=True)
        self.seed()
        self.cli("disable")
        self.assertFalse(self.cli("recall", "angular")["enabled"])

    def test_pair_and_retirement(self):
        self.assertEqual(self.seed(), self.seed())
        self.assertFalse(self.cli("recall", "angular")["lessons"])
        for _ in range(2):
            self.assertEqual(self.cli("compare", "angular", "1", "a-role", data=PAIR),
                             {"state": "active"})
        self.assertEqual(len(self.cli("recall", "angular", "--query", "РОЛЬ")["lessons"]), 1)
        self.cli("probe", "angular", "1", "other", "regression")
        self.assertFalse(self.cli("recall", "angular")["lessons"])
        self.assertEqual(self.cli("forget", "angular", "1")["deleted"], 1)
        self.assertFalse(self.cli("list", "angular")["lessons"])

    def test_incomplete_pair_rolls_back(self):
        self.seed()
        self.cli("compare", "angular", "1", "a-role",
                 data=dict(PAIR, after={"a-role-defect": True}), fail=True)
        self.assertEqual(self.cli("probe", "angular", "1", "ctrl", "control")["state"],
                         "candidate")

    def test_no_gain_or_false_positive(self):
        self.seed()
        self.cli("compare", "angular", "1", "a-role", data=dict(PAIR, before=PAIR["after"]))
        self.assertFalse(self.cli("recall", "angular")["lessons"])
        self.cli("probe", "angular", "1", "a-role-defect", "gain", fail=True)
        self.assertEqual(self.cli("probe", "angular", "1", "bad", "regression")["state"],
                         "retired")

    def test_scope_and_minimization(self):
        self.seed()
        self.cli("propose", "angular", data=dict(RECORD, evidence="https://internal"), fail=True)
        self.cli("probe", "csharp", "1", "sample", "gain", fail=True)
        self.assertFalse(self.cli("list", "csharp")["lessons"])
        self.cwd = self.root / "other"
        (self.cwd / ".git").mkdir(parents=True)
        self.assertFalse(self.cli("recall", "angular")["enabled"])

    @unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
    def test_google_library(self):
        self.seed()
        self.cli("compare", "angular", "1", "a-role", data=PAIR)
        result = self.cli("harness2", "angular")
        self.assertEqual(result["entries"], ["lesson-1"])
        library = Path(result["library"])
        self.assertIn("роль", (library / "INDEX.md").read_text(encoding="utf-8"))
        self.assertTrue((library / "harnesses/lesson-1/EXPERIENCE.md").is_file())

    def test_control_failure_retires_rule(self):
        self.seed()
        bad = dict(PAIR, after={"a-role-defect": True, "a-role-control": True})
        result = self.cli("compare", "angular", "1", "a-role", data=bad)
        self.assertEqual(result["state"], "retired")
        self.cli("probe", "angular", "1", "another", "control")
        self.assertFalse(self.cli("recall", "angular")["lessons"])

    def test_trigger_is_opt_in(self):
        self.cli("enable")
        result = self.cli("propose", "angular", "--topic", "role", data=RECORD)
        self.assertEqual(result["state"], "candidate")
        self.assertFalse(self.cli("recall", "angular")["lessons"])

    def test_message_feedback_is_opt_in_scoped_and_replaceable(self):
        scope, topic = "ru-colleague", "message-tone"
        self.assertEqual(self.cli("message-context", scope),
                         {"enabled": False, "preferences": [], "lessons": []})
        self.assertFalse((self.root / ".review-memory").exists())
        self.cli("message-feedback", scope, topic, data={"lesson": "Start with the answer"}, fail=True)
        self.cli("enable")
        feedback = {"lesson": "Start with the answer"}
        self.assertTrue(self.cli("message-feedback", scope, topic, data=feedback)["changed"])
        self.assertFalse(self.cli("message-feedback", scope, topic, data=feedback)["changed"])
        self.assertEqual(self.cli("message-context", scope)["preferences"],
                         [{"topic": topic, "lesson": feedback["lesson"]}])
        self.assertEqual(self.cli("message-context", "en-oss")["preferences"], [])
        self.cli("message-feedback", scope, topic, data={"lesson": "Lead with the concrete change"})
        self.assertEqual(self.cli("message-context", scope)["preferences"],
                         [{"topic": topic, "lesson": "Lead with the concrete change"}])
        self.cli("message-feedback", scope, topic, data={"lesson": "https://private.example"}, fail=True)
        self.cli("message-feedback", scope, topic, data={"lesson": "Keep it short", "raw": "private"}, fail=True)
        self.cli("message-feedback", scope, "unknown", data=feedback, fail=True)
        self.cli("disable")
        self.assertEqual(self.cli("message-context", scope)["preferences"], [])
        self.cli("enable")
        self.assertEqual(self.cli("forget-message-feedback", scope, topic)["deleted"], 1)
        self.assertEqual(self.cli("message-context", scope)["preferences"], [])
        self.assertFalse(self.cli("list", "angular")["lessons"])

    def test_message_lessons_follow_enabled_topic_in_each_scope(self):
        self.cli("enable")
        scope, other = "ru-colleague", "en-oss"
        tone, repetition = "message-tone", "message-repetition"
        self.cli("message-feedback", scope, tone, data={"lesson": "Lead with the result"})
        self.cli("message-feedback", scope, repetition, data={"lesson": "Avoid repeated openings"})
        self.cli("message-feedback", other, tone, data={"lesson": "Use a natural tone"})
        ids = {}
        for topic in (tone, repetition):
            record = self.cli("propose", "message", data={
                "cue": f"Check {topic}", "lesson": f"Review the response for {topic}",
                "evidence": f"Harness² synthetic pair {topic} with control"})
            ids[topic] = record["id"]
            for outcome in ("gain", "control"):
                self.cli("probe", "message", str(record["id"]), outcome, outcome)
        self.assertEqual({row["id"] for row in self.cli("message-context", scope)["lessons"]},
                         {ids[tone], ids[repetition]})
        self.assertEqual([row["id"] for row in self.cli("message-context", other)["lessons"]],
                         [ids[tone]])
        self.cli("forget-message-feedback", scope, tone)
        self.assertEqual([row["id"] for row in self.cli("message-context", scope)["lessons"]],
                         [ids[repetition]])
        self.assertEqual([row["id"] for row in self.cli("message-context", other)["lessons"]],
                         [ids[tone]])
        self.cli("message-feedback", scope, tone, data={"lesson": "Lead with the answer"})
        self.assertEqual({row["id"] for row in self.cli("message-context", scope)["lessons"]},
                         {ids[tone], ids[repetition]})
        self.assertEqual(len(self.cli("list", "message")["lessons"]), 2)

    def test_existing_database_without_message_table(self):
        self.seed()
        import sqlite3
        path = next((self.root / ".review-memory").rglob("memory.sqlite3"))
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE IF EXISTS message_preferences")
        self.assertEqual(self.cli("message-context", "ru-colleague"),
                         {"enabled": True, "preferences": [], "lessons": []})
        self.cli("message-feedback", "ru-colleague", "message-tone",
                 data={"lesson": "Lead with the answer"})
        self.assertEqual(len(self.cli("message-context", "ru-colleague")["preferences"]), 1)

    def test_message_training_failure_preserves_correction_and_deduplicates(self):
        self.cli("enable")
        path = next((self.root / ".review-memory").rglob("memory.sqlite3"))
        # Invalid provider config proves the opt-in boundary without any model calls.
        path.with_suffix(".model").write_text("https://invalid.example", encoding="utf-8")
        scope, topic = "en-colleague", "message-tone"
        self.assertTrue(self.cli("message-feedback", scope, topic,
                                 data={"lesson": "Start with the result"})["changed"])
        correction = {"lesson": "Avoid ceremonial openings"}
        self.cli("message-feedback", scope, topic, "--train", data=correction, fail=True)
        self.assertEqual(self.cli("message-context", scope)["preferences"],
                         [{"topic": topic, "lesson": correction["lesson"]}])
        self.assertFalse(self.cli("message-feedback", scope, topic, "--train",
                                  data=correction)["changed"])
        self.assertEqual(self.cli("message-context", scope)["lessons"], [])
