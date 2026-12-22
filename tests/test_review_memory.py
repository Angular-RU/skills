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

    def test_message_preferences(self):
        self.cli("style", "brief", "on", fail=True)
        self.cli("enable")
        self.assertEqual(self.cli("recall", "messages")["preferences"], [])
        self.cli("style", "private text", "on", fail=True)
        self.assertTrue(self.cli("style", "brief", "on")["changed"])
        self.assertFalse(self.cli("style", "brief", "on")["changed"])
        self.cli("style", "voice", "on")
        item = self.cli("propose", "messages", data=dict(RECORD, cue="voice example"))
        for outcome in ("gain", "control"):
            self.cli("probe", "messages", str(item["id"]), outcome, outcome)
        self.assertEqual(len(self.cli("recall", "messages")["lessons"]), 1)
        self.assertFalse(self.cli("recall", "angular")["lessons"])
        self.cli("style", "voice", "off")
        result = self.cli("recall", "messages")
        self.assertEqual(result["preferences"], ["brief"])
        self.assertEqual(result["lessons"], [])
        self.cli("disable")
        self.cli("style", "brief", "off", fail=True)
        self.assertFalse(self.cli("recall", "messages")["enabled"])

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
