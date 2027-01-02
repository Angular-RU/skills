"""Regression cases for consent, project-local setup and recursion budget."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"
sys.path.insert(0, str(SCRIPTS))
import learn
import memory
sys.path.pop(0)


class SetupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "project-memory" / "memory.sqlite3"
        self.config = self.path.with_suffix(".model")
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root)}).start()
        patch("memory.location", return_value=self.path).start()
        self.args = argparse.Namespace(model="local:7b", provider="ollama",
                                       rounds=1, yes=True, install=False)

    def test_status_is_read_only_even_when_memory_does_not_exist(self):
        with patch("learn.harness_api") as api, patch("learn.classify") as classify:
            report = learn.local_status(self.path)
        self.assertFalse(report["enabled"])
        self.assertFalse(report["automatic"])
        self.assertEqual(report["harness_api"], "not-checked")
        self.assertFalse(self.path.parent.exists())
        api.assert_not_called()
        classify.assert_not_called()

    def test_setup_without_consent_does_not_install_or_write(self):
        self.args.yes = False
        self.args.install = True
        with patch("learn.subprocess.run") as run:
            with self.assertRaises(ValueError):
                learn.setup(self.path, self.args)
        run.assert_not_called()
        self.assertFalse(self.path.parent.exists())

    def test_setup_refuses_system_python(self):
        self.args.install = True
        with patch("learn.sys.prefix", sys.base_prefix), patch("learn.subprocess.run") as run:
            with self.assertRaises(ValueError):
                learn.setup(self.path, self.args)
        run.assert_not_called()
        self.assertFalse(self.path.parent.exists())

    @patch("learn.harness_revision", return_value="missing")
    @patch("learn.sys.prefix", "/venv")
    @patch("learn.sys.version_info", (3, 12, 16))
    def test_failed_install_keeps_memory_and_config_absent(self, *_):
        self.args.install = True
        with (patch("memory.validate_venv_python", return_value="/venv/bin/python"),
              patch.dict(os.environ, PIP_TARGET="/outside", PIP_CONFIG_FILE="/untrusted",
                         GIT_CONFIG_GLOBAL="/foreign", REVIEW_MODEL_CLI="/example"),
              patch("learn.subprocess.run", side_effect=subprocess.CalledProcessError(1, ["pip"])) as run):
            with self.assertRaises(subprocess.CalledProcessError):
                learn.setup(self.path, self.args)
        run.assert_called_once()
        command = run.call_args.args[0]
        self.assertEqual(command[:4], [sys.executable, "-I", "-m", "pip"])
        self.assertIn("--isolated", command)
        self.assertIn("--require-virtualenv", command)
        self.assertIn("--no-deps", command)
        self.assertEqual(command[-1], "git+" + learn.HARNESS_URL + ".git@" + learn.HARNESS_REVISION)
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertNotIn("PIP_TARGET", env)
        self.assertNotIn("REVIEW_MODEL_CLI", env)
        self.assertFalse(self.path.parent.exists())

    @patch("learn.harness_revision", return_value="pinned")
    @patch("learn.harness_api", return_value=True)
    @patch("learn.sys.prefix", "/venv")
    @patch("learn.sys.version_info", (3, 12, 16))
    def test_setup_checkout_rounds_and_probe_have_no_memory_writes(self, *_):
        with patch("memory.validate_venv_python", return_value="/venv/bin/python"):
            result = learn.setup(self.path, self.args)
        self.assertTrue(result["automatic"])
        self.assertEqual((result["rounds"], result["watcher_rounds"]), (1, 1))
        self.assertEqual(learn.settings(self.config.read_text())["rounds"], 1)
        before = self.path.read_bytes(), self.config.read_bytes()
        with patch("memory.validate_venv_python", return_value="/venv/bin/python"), patch("learn.classify") as classify:
            self.assertTrue(learn.doctor(self.path, argparse.Namespace(probe=False, yes=False))
                            ["local_checks_passed"])
            with self.assertRaises(ValueError):
                learn.doctor(self.path, argparse.Namespace(probe=True, yes=False))
            classify.assert_not_called()
        with patch("memory.validate_venv_python", return_value="/venv/bin/python"), patch("learn.classify", return_value={"violation": False, "reason": "control"}) as classify:
            result = learn.doctor(self.path, argparse.Namespace(probe=True, yes=True))
            self.assertEqual(result["provider_probe"], "passed")
            classify.assert_called_once()
            self.assertEqual(classify.call_args.args[-1], [])
        with patch("memory.validate_venv_python", return_value="/venv/bin/python"), patch("learn.classify", side_effect=ValueError("provider unavailable")):
            with self.assertRaises(ValueError):
                learn.doctor(self.path, argparse.Namespace(probe=True, yes=True))
        self.assertEqual(before, (self.path.read_bytes(), self.config.read_bytes()))
        memory.execute(argparse.Namespace(action="disable"))
        paused = learn.local_status(self.path)
        self.assertFalse(paused["automatic"])
        self.assertTrue(paused["model_configured"])
        memory.execute(argparse.Namespace(action="enable"))
        self.assertTrue(learn.local_status(self.path)["automatic"])

    @patch("learn.harness_revision", return_value="pinned")
    @patch("learn.harness_api", return_value=True)
    @patch("learn.sys.prefix", "/venv")
    @patch("learn.sys.version_info", (3, 12, 16))
    def test_provider_failure_never_enables_unconfigured_project(self, *_):
        self.args.provider = "custom"
        with patch("memory.validate_venv_python", return_value="/venv/bin/python"), patch.dict(os.environ, {"REVIEW_MODEL_CLI": "relative"}):
            with self.assertRaises(ValueError):
                learn.setup(self.path, self.args)
        self.assertFalse(self.path.parent.exists())

    def test_round_budget_persisted_and_manual_override(self):
        memory.execute(argparse.Namespace(action="enable"))
        run = argparse.Namespace(action="run", domain="engineering", topic="coverage",
                                 candidate=None, rounds=None)
        with (sqlite3.connect(self.path) as db,
              patch("learn.policy.claim", return_value=("claimed", None)),
              patch("learn.policy.keepalive"), patch("learn.policy.finish", return_value=True),
              patch("learn.train", return_value={"status": "active"}) as train):
            db.row_factory = sqlite3.Row
            # Backwards compatibility: old plain-text Ollama and JSON CLAUDE settings
            for old in ("local:7b", '{"provider":"claude","model":"sonnet"}'):
                self.config.write_text(old)
                learn.dispatch(db, run, self.path)
                self.assertEqual(train.call_args.args[4], 2)
                run.default_rounds = 1
                learn.dispatch(db, run, self.path)
                self.assertEqual(train.call_args.args[4], 1)
                del run.default_rounds
            self.args.action = "on"
            learn.dispatch(db, self.args, self.path)
            learn.dispatch(db, run, self.path)
            self.assertEqual(train.call_args.args[4], 1)
            run.default_rounds = 1
            self.args.rounds = 2
            learn.dispatch(db, self.args, self.path)
            learn.dispatch(db, run, self.path)
            self.assertEqual(train.call_args.args[4], 2)
            run.rounds = 1
            learn.dispatch(db, run, self.path)
            self.assertEqual(train.call_args.args[4], 1)
            for invalid in (True, 0, 3, "1"):
                self.config.write_text(json.dumps(dict(provider="ollama", model="local", rounds=invalid)))
                with self.assertRaises(ValueError):
                    learn.dispatch(db, run, self.path)


@unittest.skipUnless(importlib.util.find_spec("harness2"), "optional Google Harness²")
class EntryPointTests(unittest.TestCase):
    def test_actual_cli_rounds_from_propose_and_message_feedback(self):
        # The real Harness² stages must use the persisted one-round budget,
        # without sending the actual candidate or style preference to the CLI.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            project = root / "project"
            project.mkdir()
            (project / ".git").mkdir()
            cli = root / "model"
            cli.write_text("#!" + sys.executable + "\n" + """import json, sys
data = json.load(sys.stdin)
assert "PRIVATE" not in repr(data)
if "observations" in data:
    answer = {"lesson": "Check the actual invariant?"}
else:
    example = data["example"]
    defect = example in (
        "It checks only status 200.",
        "Expected and actual are both read from the same response.",
        "Context: a colleague asked if a type was renamed. Reply: Thank you for your feedback. I have successfully renamed the type as requested.",
        "Context: a teammate asks if a small fix is done. Reply: I would like to inform you that the requested change has been implemented.")
    answer = {"violation": defect and bool(data["hypotheses"]), "reason": "Synthetic response"}
print(json.dumps({"subtype": "success", "is_error": False, "result": json.dumps(answer)}))
""", encoding="utf-8")
            cli.chmod(0o700)
            env = dict(os.environ, HOME=str(home), REVIEW_MODEL_CLI=str(cli))
            def execute(script, *args, data=None, check=True, cwd=project, python=sys.executable):
                completed = subprocess.run([python, "-I", str(SCRIPTS / script), *args],
                                           cwd=cwd, env=env, input=data, text=True,
                                           capture_output=True, check=check)
                return completed, [json.loads(line) for line in completed.stdout.splitlines()]
            _, initial = execute("learn.py", "status")
            self.assertFalse(initial[0]["enabled"])
            self.assertFalse((home / ".review-memory").exists())
            if (learn.harness_revision() == "pinned" and sys.version_info[:2] == (3, 12)
                    and sys.prefix != sys.base_prefix):
                _, setup = execute("learn.py", "setup", "example/model", "--provider", "custom",
                                   "--rounds", "1", "--yes")
                self.assertTrue(setup[0]["automatic"])
                self.assertEqual(setup[0]["configured_python"], sys.executable)
                base_python = sys._base_executable
                _, other_interpreter = execute("learn.py", "status", python=base_python)
                self.assertFalse(other_interpreter[0]["configured_python_matches"])
                _, diagnosed = execute("learn.py", "doctor")
                self.assertEqual(diagnosed[0]["provider_probe"], "not-run")
                _, probed = execute("learn.py", "doctor", "--probe", "--yes")
                self.assertEqual(probed[0]["provider_probe"], "passed")
            else:
                base_python = sys.executable
                execute("memory.py", "enable")
                execute("learn.py", "on", "example/model", "--provider", "custom", "--rounds", "1")
            _, results = execute("memory.py", "propose", "engineering", "--topic", "coverage",
                                 data=json.dumps(dict(cue="PRIVATE cue", lesson="PRIVATE lesson", evidence="PRIVATE observation")), python=base_python)
            self.assertEqual(results[1]["results"][0]["rounds"], 1)
            _, results = execute("memory.py", "message-feedback", "ru-colleague", "message-tone",
                                 "--train", data='{"lesson":"PRIVATE style"}', python=base_python)
            self.assertEqual(results[1]["results"][0]["rounds"], 1)
            other = root / "other"
            other.mkdir()
            (other / ".git").write_text("gitdir: fixture")
            _, other_status = execute("learn.py", "status", cwd=other)
            self.assertFalse(other_status[0]["automatic"])
            storage = home / ".review-memory"
            self.assertEqual(len([p for p in storage.iterdir() if p.is_dir()]), 1)
            self.assertTrue((storage / "training.sqlite3").is_file())
            self.assertFalse((storage / "defaults.json").exists())
            completed, _ = execute("learn.py", "on", "example/model", "--provider", "custom",
                                   "--rounds", "3", check=False)
            self.assertNotEqual(completed.returncode, 0)
