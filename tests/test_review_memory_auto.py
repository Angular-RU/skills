"""Global opt-in, migrations and bounded automatic training without network or models."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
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
import policy
sys.path.pop(0)

RECORD = {"cue": "scope", "lesson": "Check the selected scope", "evidence": "Confirmed observation"}


class GlobalMemoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.other = self.root / "other"
        for project in (self.project, self.other):
            (project / ".git").mkdir(parents=True)
        env = patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        self.entry = dict(state="enabled", provider="ollama", model="local:7b", rounds=1,
                          python=sys.executable, cli=None, daily_limit=48)

    def cli(self, script, *args, data=None, project=None, fail=False):
        result = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args],
                                cwd=project or self.project,
                                input=json.dumps(data), text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2 if fail else 0, result.stderr)
        return None if fail else json.loads(result.stdout)

    def path(self, project=None):
        import hashlib
        key = hashlib.sha256(os.fsencode(project or self.project)).hexdigest()
        return self.home / ".review-memory" / key / "memory.sqlite3"

    def test_unconfigured_refusal_and_no_model_or_install(self):
        result = self.cli("learn.py", "status", "--global", project=self.root)
        self.assertEqual(result["global_state"], "unconfigured")
        self.cli("learn.py", "setup", "local", "--global", "--install", fail=True)
        self.assertFalse(policy.root().exists())
        self.cli("learn.py", "decline", "--global", project=self.root)
        self.assertEqual(self.cli("learn.py", "status", "--global")["global_state"], "declined")
        self.assertFalse(self.cli("memory.py", "recall", "angular")["enabled"])
        self.assertFalse(self.path().exists())
        self.assertEqual(set(policy.defaults()), {"state"})
        self.assertEqual((policy.root() / "defaults.json").stat().st_mode & 0o777, 0o600)

    def test_global_setup_saves_pinned_executable_and_checks_without_model(self):
        cli = self.root / "approved-cli"
        cli.write_text("fixture")
        cli.chmod(0o700)
        args = argparse.Namespace(global_scope=True, yes=True, install=False, provider="custom",
                                  model="approved/model", rounds=1, cli=str(cli), daily_limit=48)
        with patch("learn.harness_revision", return_value="pinned"), patch("learn.harness_api", return_value=True),              patch("learn.sys.prefix", "/venv"), patch("learn.sys.version_info", (3, 12, 16)),              patch("memory.validate_venv_python", return_value="/venv/bin/python"),              patch("learn.subprocess.run") as run, patch("learn.classify") as classify:
            report = learn.setup(None, args)
            self.assertTrue(report["automatic"])
            self.assertTrue(learn.doctor(None, argparse.Namespace(global_scope=True, probe=False, yes=False))["local_checks_passed"])
            run.assert_not_called()
            classify.assert_not_called()
        config = policy.defaults()
        self.assertEqual(config["cli"], str(cli))
        self.assertEqual(config["python"], "/venv/bin/python")
        self.assertEqual(config["rounds"], 1)
        self.assertEqual(config["daily_limit"], 48)
        self.assertFalse(self.path().exists())
        self.assertFalse(self.path(self.other).exists())
        self.assertEqual(learn.provider_for(json.dumps({k: config[k] for k in ("provider","model","rounds","python","cli")})).executable, str(cli))

    def test_global_setup_failure_no_defaults(self):
        args = argparse.Namespace(global_scope=True, yes=True, install=True, provider="ollama",
                                  model="local", rounds=1, cli=None, daily_limit=48)
        with patch("learn.harness_revision", return_value="missing"), patch("learn.sys.prefix", "/venv"),              patch("learn.sys.version_info", (3, 12, 16)), patch("memory.validate_venv_python", return_value="/venv/bin/python"),              patch("learn.subprocess.run", side_effect=subprocess.CalledProcessError(1, ["pip"])):
            with self.assertRaises(subprocess.CalledProcessError):
                learn.setup(None, args)
        self.assertFalse(policy.root().exists())

    def test_inheritance_readonly_local_override_and_global_stop(self):
        policy.save_defaults(self.entry)
        status = self.cli("learn.py", "status")
        self.assertTrue(status["automatic"])
        self.assertEqual(status["model"], "local:7b")
        self.assertFalse(self.path().exists())
        self.assertEqual(self.cli("memory.py", "--read-only", "recall", "angular"),
                         {"enabled": True, "lessons": []})
        self.cli("memory.py", "--read-only", "propose", "angular", data=RECORD, fail=True)
        self.assertFalse(self.path().exists())
        self.cli("memory.py", "recall", "angular")
        self.assertTrue(self.path().exists())
        self.assertFalse(self.path(self.other).exists())
        self.cli("memory.py", "propose", "angular", "--confirmed-user", data=RECORD)
        self.assertEqual(self.cli("memory.py", "recall", "angular", project=self.other)["lessons"], [])
        self.cli("learn.py", "on", "project:8b")
        self.assertEqual(self.cli("learn.py", "status")["model"], "project:8b")
        self.cli("learn.py", "off")
        self.assertFalse(self.cli("learn.py", "status")["automatic"])
        self.assertTrue(self.cli("memory.py", "recall", "angular")["enabled"])
        self.assertTrue(self.cli("learn.py", "status", project=self.other)["automatic"])
        self.cli("learn.py", "on", "project:8b")
        self.cli("learn.py", "off", "--global", project=self.root)
        for project in (self.project, self.other):
            self.assertFalse(self.cli("learn.py", "status", project=project)["automatic"])
            self.assertFalse(self.cli("memory.py", "recall", "angular", project=project)["enabled"])
        self.assertTrue(self.path().is_file())
        self.assertEqual(self.path().with_suffix(".model").read_text(),
                         '{"provider": "ollama", "model": "project:8b"}')

    def test_disable_before_database_creation_beats_global_defaults(self):
        self.cli("memory.py", "disable")
        policy.save_defaults(self.entry)
        self.assertFalse(self.cli("memory.py", "recall", "engineering")["enabled"])
        self.assertFalse(self.path().exists())
        self.assertFalse(self.cli("learn.py", "status")["automatic"])
        self.cli("memory.py", "enable")
        self.assertTrue(self.cli("learn.py", "status")["automatic"])

    def test_defaults_symlink_and_permissions_rejected(self):
        policy.root().mkdir()
        other = self.root / "unrelated"
        other.write_text("unchanged")
        target = policy.root() / "defaults.json"
        target.symlink_to(other)
        self.cli("learn.py", "status", "--global", fail=True)
        self.cli("learn.py", "off", "--global", fail=True)
        self.assertEqual(other.read_text(), "unchanged")
        target.unlink()
        target.write_text(json.dumps(self.entry))
        target.chmod(0o644)
        self.cli("learn.py", "status", "--global", fail=True)

    def test_user_source_migration_retires_on_regression_and_model_stays_candidate(self):
        path = self.path()
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript(memory.SCHEMA.replace(" source TEXT NOT NULL DEFAULT 'model',\n", ""))
            db.execute("INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES(?,?,?,?,?)",
                       ("angular", "legacy", "Old active", "Old observation", "active"))
            db.commit()
        old_bytes = path.read_bytes()
        rows = self.cli("memory.py", "--read-only", "recall", "angular")["lessons"]
        self.assertEqual(rows[0]["source"], "legacy")
        self.assertEqual(path.read_bytes(), old_bytes)
        model = self.cli("memory.py", "propose", "angular", data=RECORD)
        self.assertEqual(model["state"], "candidate")
        self.assertEqual(self.cli("memory.py", "list", "angular")["lessons"][0]["source"], "model")
        user = self.cli("memory.py", "propose", "angular", "--confirmed-user", data=RECORD)
        self.assertEqual(user["id"], model["id"])
        self.assertEqual(user["state"], "active")
        rows = self.cli("memory.py", "recall", "angular")["lessons"]
        self.assertEqual(rows[0]["source"], "user")
        self.cli("memory.py", "probe", "angular", str(user["id"]), "neutral-check", "neutral")
        self.assertIn(user["id"], [x["id"] for x in self.cli("memory.py", "recall", "angular")["lessons"]])
        self.cli("memory.py", "probe", "angular", str(user["id"]), "bad-check", "regression")
        self.assertNotIn(user["id"], [x["id"] for x in self.cli("memory.py", "recall", "angular")["lessons"]])
        self.assertEqual(self.cli("memory.py", "propose", "angular", "--confirmed-user", data=RECORD)["state"], "retired")

    def test_atomic_daily_limit_shared_across_threads_and_reset(self):
        policy.save_defaults(dict(self.entry, daily_limit=5))
        def attempt(_):
            try:
                policy.reserve_call()
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(24))), 5)
        self.assertEqual(policy.remaining(), 0)
        self.assertEqual(self.cli("learn.py", "status", "--global")["daily_remaining"], 0)
        with patch("policy.day", return_value="2099-01-01"):
            self.assertEqual(policy.remaining(), 5)
            policy.reserve_call()
            self.assertEqual(policy.remaining(), 4)

    def test_dedup_and_actual_call_budget_in_dispatch(self):
        for project in (self.project, self.other):
            self.cli("memory.py", "enable", project=project)
            self.cli("learn.py", "on", "local:7b", project=project)
            self.cli("memory.py", "propose", "engineering", "--confirmed-user", data=RECORD, project=project)
        policy.save_defaults(dict(self.entry, daily_limit=2))
        args = argparse.Namespace(action="run", domain="engineering", topic="coverage", candidate=1, rounds=1)
        sent = []
        def transport(job, payload):
            sent.append(payload)
            return {}
        def synthetic(db, domain, topic, model, rounds, candidate, enabled, hint):
            model("synthetic", {"example": "public example"})
            return {"status": "active"}
        class Fake:
            calls = 0
            __call__ = staticmethod(transport)
        def run(project):
            with closing(sqlite3.connect(self.path(project))) as db:
                db.row_factory = sqlite3.Row
                return learn.dispatch(db, args, self.path(project))["results"][0]["status"]
        with patch("learn.provider_for", return_value=Fake()), patch("learn.train", side_effect=synthetic):
            self.assertEqual(run(self.project), "active")
            self.assertEqual(run(self.other), "already-attempted")
            self.assertEqual(policy.remaining(), 1)
            self.assertNotIn(RECORD["lesson"], str(sent))
            self.path(self.other).with_suffix(".model").write_text("another:7b")
            self.assertEqual(run(self.other), "active")
            self.assertEqual(policy.remaining(), 0)
            self.path(self.other).with_suffix(".model").write_text("third:7b")
            self.assertEqual(run(self.other), "daily-limit")
        self.assertEqual(len(sent), 2)
        self.assertNotIn(RECORD["lesson"].encode(), policy.ledger_path().read_bytes())

    def test_dedup_distinguishes_harness_revision(self):
        entry = {"provider": "ollama", "model": "same"}
        args = ("engineering", "coverage", RECORD["lesson"], entry)
        status, lease = policy.claim(*args, "missing")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "active"))
        self.assertEqual(policy.claim(*args, "missing"), ("already-attempted", None))
        status, lease = policy.claim(*args, learn.HARNESS_REVISION)
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "no-gain"))

    def test_provider_error_still_consumes_budget_and_retries_next_day(self):
        self.cli("memory.py", "enable")
        self.cli("learn.py", "on", "local:7b")
        args = argparse.Namespace(action="run", domain="engineering", topic="coverage", candidate=None, rounds=1)
        class Broken:
            calls = 0
            def __call__(self, *_):
                raise TimeoutError("private")
        def synthetic(db, domain, topic, model, *args):
            model("synthetic", {})
        with closing(sqlite3.connect(self.path())) as db:
            db.row_factory = sqlite3.Row
            with patch("learn.provider_for", return_value=Broken()), patch("learn.train", side_effect=synthetic):
                with self.assertRaises(TimeoutError):
                    learn.dispatch(db, args, self.path())
                result = learn.dispatch(db, args, self.path())
                self.assertEqual(result["results"][0]["status"], "retry-later")
                self.assertEqual(policy.remaining(), 47)
                with patch("policy.day", return_value="2099-01-01"):
                    with self.assertRaises(TimeoutError):
                        learn.dispatch(db, args, self.path())
                    self.assertEqual(policy.remaining(), 47)
        self.assertEqual(policy.remaining(), 47)

    def test_confirmed_feedback_survives_training_failure(self):
        self.cli("memory.py", "enable")
        policy.save_defaults(dict(self.entry, python="/missing/venv/bin/python"))
        result = subprocess.run([sys.executable, "-I", str(SCRIPTS / "memory.py"),
                                 "propose", "engineering", "--confirmed-user", "--topic", "coverage"],
                                cwd=self.project, input=json.dumps(RECORD), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(output[0]["state"], "active")
        self.assertEqual(output[1]["training_status"], "INCOMPLETE")
        self.assertEqual(self.cli("memory.py", "recall", "engineering")["lessons"][0]["source"], "user")

    @unittest.skipUnless(learn.harness_revision() == "pinned" and
                         sys.version_info[:2] == (3, 12) and sys.prefix != sys.base_prefix,
                         "optional pinned Harness² environment")
    def test_global_auto_real_harness_with_fake_cli_only(self):
        cli = self.root / "fake-model"
        cli.write_text("#!" + sys.executable + "\n" + """import json, sys
from pathlib import Path
data = json.load(sys.stdin)
assert "PRIVATE" not in repr(data)
with Path(__file__).with_suffix(".calls").open("a") as log:
    log.write("call\\n")
if "observations" in data:
    answer = {"lesson": "Check the actual invariant?"}
else:
    defect = data["example"] in ("It checks only status 200.",
        "Expected and actual are both read from the same response.")
    answer = {"violation": defect and bool(data["hypotheses"]), "reason": "Synthetic stub"}
print(json.dumps({"subtype": "success", "is_error": False, "result": json.dumps(answer)}))
""")
        cli.chmod(0o700)
        self.cli("learn.py", "setup", "example/model", "--provider", "custom", "--cli", str(cli),
                 "--global", "--rounds", "1", "--yes", project=self.root)
        self.assertTrue(self.cli("learn.py", "doctor", "--global", project=self.root)["local_checks_passed"])
        self.assertFalse(self.path().exists())
        def propose(project):
            proc = subprocess.run([sys._base_executable, "-I", str(SCRIPTS / "memory.py"),
                                   "propose", "engineering", "--confirmed-user", "--topic", "coverage"],
                                  cwd=project, input=json.dumps(dict(cue="PRIVATE cue", lesson="PRIVATE lesson",
                                                                     evidence="PRIVATE observation")),
                                  text=True, capture_output=True, timeout=60, check=True)
            return [json.loads(line) for line in proc.stdout.splitlines()]
        first = propose(self.project)
        self.assertEqual(first[0]["state"], "active")
        self.assertEqual(first[1]["results"][0]["status"], "active")
        calls = len(cli.with_suffix(".calls").read_text().splitlines())
        self.assertGreater(calls, 0)
        self.assertEqual(self.cli("learn.py", "status", "--global")["daily_remaining"], 48 - calls)
        second = propose(self.other)
        self.assertEqual(second[0]["state"], "active")
        self.assertEqual(second[1]["results"][0]["status"], "already-attempted")
        self.assertEqual(len(cli.with_suffix(".calls").read_text().splitlines()), calls)
        self.assertEqual(self.cli("memory.py", "recall", "engineering", project=self.other)["lessons"][0]["source"], "user")
