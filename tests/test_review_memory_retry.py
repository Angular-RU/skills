"""Regression cases for daily retry, cross-process leases and legacy ledger migration."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event, Timer
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"
sys.path.insert(0, str(SCRIPTS))
import learn
import memory
import policy
sys.path.pop(0)

DAY = "2026-01-01"
NEXT = "2026-01-02"
ENTRY = {"provider": "custom", "model": "fixture"}


class RetryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root),
                                     "REVIEW_MODEL_CLI": str(self.root / "fake-cli")})
        env.start()
        self.addCleanup(env.stop)
        self.today = patch("policy.day", return_value=DAY).start()
        self.clock = patch("policy.now", return_value=1000).start()
        self.addCleanup(patch.stopall)
        self.path = self.root / "project" / "memory.sqlite3"
        self.path.parent.mkdir()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(memory.SCHEMA)
        self.path.with_suffix(".model").write_text(json.dumps(ENTRY))
        self.args = argparse.Namespace(action="run", domain="engineering", topic="coverage",
                                       candidate=None, rounds=1)

    def claim(self, lesson=None, *, topic="coverage", entry=ENTRY, revision="fixture"):
        return policy.claim("engineering", topic, lesson, entry, revision)

    def status(self):
        return learn.dispatch(self.db, self.args, self.path)["results"][0]["status"]

    def test_only_completed_outcomes_are_permanently_deduplicated(self):
        for outcome in ("active", "no-gain", "rejected", "already-reviewed"):
            with self.subTest(outcome=outcome):
                self.today.return_value = DAY
                status, lease = self.claim(outcome)
                self.assertEqual(status, "claimed")
                self.assertEqual(self.claim(outcome)[0], "in-progress")
                self.assertTrue(policy.finish(lease, outcome))
                with closing(sqlite3.connect(policy.ledger_path())) as db:
                    self.assertEqual(db.execute("SELECT state FROM attempts WHERE key=?", (lease.key,)).fetchone(),
                                     (outcome,))
                self.assertEqual(self.claim(outcome), ("already-attempted", None))
                self.today.return_value = NEXT
                self.assertEqual(self.claim(outcome), ("already-attempted", None))

    def test_incomplete_outcome_can_retry_but_not_twice_on_same_day(self):
        status, lease = self.claim("candidate")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "candidate"))
        self.assertEqual(self.claim("candidate"), ("retry-later", None))
        self.today.return_value = NEXT
        status, lease = self.claim("candidate")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "active"))

    def test_failure_after_midnight_does_not_allow_immediate_retry(self):
        status, lease = self.claim("midnight")
        self.assertEqual(status, "claimed")
        self.today.return_value = NEXT
        self.assertTrue(policy.finish(lease, None))
        self.assertEqual(self.claim("midnight"), ("retry-later", None))
        self.today.return_value = "2026-01-03"
        status, lease = self.claim("midnight")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "no-gain"))

    def test_cli_errors_timeouts_and_invalid_answers_retry_and_keep_charges(self):
        def run_one(db, domain, topic, model, *args):
            learn.classify(model, "synthetic contract", "synthetic example", [])
            return {"status": "no-gain"}

        valid = json.dumps(dict(subtype="success", is_error=False,
                                result=json.dumps({"violation": False, "reason": "fixture"})))
        invalid = json.dumps(dict(subtype="success", is_error=False, result="{}"))
        scenarios = [
            ("cli-failure", subprocess.CompletedProcess([], 1, ""), ValueError),
            ("timeout", subprocess.TimeoutExpired("fake", 120), subprocess.TimeoutExpired),
            ("invalid-json", subprocess.CompletedProcess([], 0, "invalid"), ValueError),
            ("invalid-answer", subprocess.CompletedProcess([], 0, invalid), ValueError),
        ]
        for number, (name, failure, error) in enumerate(scenarios):
            with self.subTest(name=name):
                self.path.with_suffix(".model").write_text(json.dumps(dict(ENTRY, model=name)))
                self.today.return_value = DAY
                before = policy.remaining()
                with patch("learn.train", side_effect=run_one), patch(
                        "providers.subprocess.run", side_effect=[failure, subprocess.CompletedProcess([], 0, valid)]) as cli:
                    with self.assertRaises(error):
                        self.status()
                    self.assertEqual(policy.remaining(), before - 1)
                    self.assertEqual(self.status(), "retry-later")
                    self.assertEqual(cli.call_count, 1)
                    self.today.return_value = f"2026-01-{number + 2:02d}"
                    next_before = policy.remaining()
                    self.assertEqual(self.status(), "no-gain")
                    self.assertEqual(policy.remaining(), next_before - 1)
                    self.assertEqual(self.status(), "already-attempted")
                    self.assertEqual(cli.call_count, 2)
                self.today.return_value = DAY
                self.assertEqual(policy.remaining(), before - 1)

    def test_budget_exhaustion_mid_experiment_retries_next_day(self):
        policy.save_defaults(dict(ENTRY, state="enabled", rounds=1, python=sys.executable,
                                  cli=str(self.root / "fake-cli"), daily_limit=1))
        class Fake:
            calls = 0
            def __call__(self, *_):
                self.calls += 1
                return {}
        model = Fake()

        def run_two(db, domain, topic, counted, *args):
            counted("synthetic", {})
            counted("synthetic", {})
            return {"status": "active"}

        with patch("learn.provider_for", return_value=model), patch("learn.train", side_effect=run_two):
            with self.assertRaisesRegex(ValueError, "Daily training call limit"):
                self.status()
            self.assertEqual(model.calls, 1)
            self.assertEqual(policy.remaining(), 0)
            self.assertEqual(self.status(), "retry-later")
            self.assertEqual(model.calls, 1)
            self.today.return_value = NEXT
            policy.save_defaults(dict(policy.defaults(), daily_limit=2))
            self.assertEqual(self.status(), "active")
            self.assertEqual(model.calls, 2)
            self.assertEqual(policy.remaining(), 0)
        self.today.return_value = DAY
        self.assertEqual(policy.remaining(), 1)  # Original call is still charged under the new cap.

    def test_budget_blocked_before_start_can_retry_only_next_day(self):
        entry = dict(ENTRY, state="enabled", rounds=1, python=sys.executable,
                     cli=str(self.root / "fake-cli"), daily_limit=1)
        policy.save_defaults(entry)
        policy.reserve_call()
        self.assertEqual(self.claim("blocked"), ("daily-limit", None))
        policy.save_defaults(dict(entry, daily_limit=2))
        self.assertEqual(self.claim("blocked"), ("retry-later", None))
        self.assertEqual(policy.remaining(), 1)
        self.today.return_value = NEXT
        status, lease = self.claim("blocked")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "rejected"))

    def test_legacy_rows_are_unknown_not_completed_and_daily_counts_survive(self):
        ledger = policy.ledger_path()
        ledger.parent.mkdir(mode=0o700)
        key = hashlib.sha256(json.dumps(["engineering", "coverage", "legacy", ENTRY["provider"],
                                         ENTRY["model"], "fixture"], ensure_ascii=False).encode()).hexdigest()
        with closing(sqlite3.connect(ledger)) as db, db:
            db.executescript("CREATE TABLE daily(day TEXT PRIMARY KEY, calls INTEGER NOT NULL);"
                             "CREATE TABLE attempts(key TEXT PRIMARY KEY, day TEXT NOT NULL);")
            db.execute("INSERT INTO daily VALUES(?, ?)", (DAY, 7))
            db.execute("INSERT INTO attempts VALUES(?, ?)", (key, DAY))
        self.assertEqual(policy.remaining(), 41)
        self.assertEqual(self.claim("legacy"), ("retry-later", None))
        self.assertEqual(policy.remaining(), 41)
        self.today.return_value = NEXT
        status, lease = self.claim("legacy")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "active"))
        self.assertEqual(self.claim("legacy"), ("already-attempted", None))
        self.today.return_value = DAY
        self.assertEqual(policy.remaining(), 41)

    def test_topic_lock_serializes_different_keys_but_not_unrelated_topics(self):
        status, lease = self.claim("first")
        self.assertEqual(status, "claimed")
        self.assertEqual(self.claim("other", entry=dict(ENTRY, model="other")), ("in-progress", None))
        status, other = self.claim("first", topic="other-topic")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(other, "rejected"))
        self.assertTrue(policy.finish(lease, "active"))
        status, lease = self.claim("other")
        self.assertEqual(status, "claimed")
        self.assertTrue(policy.finish(lease, "active"))

    def test_heartbeat_renews_lease_during_long_experiment(self):
        status, lease = self.claim("heartbeat")
        self.assertEqual(status, "claimed")
        refreshed = Event()
        original = policy.renew

        def renew(owner):
            result = original(owner)
            if result:
                refreshed.set()
            return result

        self.clock.return_value += policy.LEASE_SECONDS // 2
        with patch("policy.HEARTBEAT_SECONDS", 0.01), patch("policy.renew", side_effect=renew):
            with policy.keepalive(lease):
                self.assertTrue(refreshed.wait(5))
                self.clock.return_value = 1000 + policy.LEASE_SECONDS + 1
                self.assertEqual(self.claim("other"), ("in-progress", None))
        self.assertTrue(policy.finish(lease, "active"))

    def test_process_crash_expires_lock_and_stale_owner_cannot_charge_or_finish(self):
        script = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
import policy
policy.day = lambda: sys.argv[2]
policy.now = lambda: 1000
status, lease = policy.claim("engineering", "coverage", None,
                             {"provider": "custom", "model": "fixture"}, "fixture")
if lease:
    policy.reserve_call(lease)
print(json.dumps([status, lease]), flush=True)
os._exit(0)
"""
        def claim_in_child(_):
            result = subprocess.run([sys.executable, "-I", "-c", script, str(SCRIPTS), DAY],
                                    capture_output=True, text=True, timeout=30, check=True)
            return json.loads(result.stdout)
        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes = list(pool.map(claim_in_child, range(6)))
        self.assertEqual(sorted(status for status, _ in outcomes), ["claimed"] + ["in-progress"] * 5)
        old = policy.Lease(*next(lease for status, lease in outcomes if status == "claimed"))
        self.assertEqual(policy.remaining(), 47)
        self.assertEqual(self.claim(), ("in-progress", None))
        self.clock.return_value += policy.LEASE_SECONDS + 1
        self.assertEqual(self.claim(), ("retry-later", None))
        self.today.return_value = NEXT
        status, new = self.claim()
        self.assertEqual(status, "claimed")
        self.assertFalse(policy.renew(old))
        self.assertFalse(policy.finish(old, "active"))
        with self.assertRaisesRegex(ValueError, "lease expired"):
            policy.reserve_call(old)
        self.assertEqual(policy.remaining(), 48)
        self.assertEqual(self.claim(), ("in-progress", None))
        policy.reserve_call(new)
        self.assertTrue(policy.finish(new, "active"))
        self.assertEqual(self.claim(), ("already-attempted", None))
        self.assertEqual(policy.remaining(), 47)
        self.today.return_value = DAY
        self.assertEqual(policy.remaining(), 47)

    def test_live_process_guard_survives_expired_lease_and_releases_on_death(self):
        script = """
import json, sys
sys.path.insert(0, sys.argv[1])
import policy
policy.day = lambda: sys.argv[2]
policy.now = lambda: 1000
with policy.topic_guard("engineering", "coverage") as acquired:
    assert acquired
    status, lease = policy.claim("engineering", "coverage", None,
                                 {"provider": "custom", "model": "fixture"}, "fixture")
    assert status == "claimed"
    policy.reserve_call(lease)
    print(json.dumps(lease), flush=True)
    sys.stdin.read()
"""
        with subprocess.Popen([sys.executable, "-I", "-c", script, str(SCRIPTS), DAY],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as child:
            deadline = Timer(15, child.kill)
            deadline.start()
            try:
                # The child deliberately does not renew: simulate a suspended worker.
                old = policy.Lease(*json.loads(child.stdout.readline()))
                self.assertEqual(policy.remaining(), 47)
                self.clock.return_value += policy.LEASE_SECONDS + 1
                self.today.return_value = NEXT
                with patch("learn.training_revision", return_value="fixture"), patch("learn.train") as train:
                    self.assertEqual(self.status(), "in-progress")
                    train.assert_not_called()
                self.assertEqual(policy.remaining(), 48)
                with policy.topic_guard("engineering", "other-topic") as acquired:
                    self.assertTrue(acquired)
            finally:
                deadline.cancel()
                child.kill()
                child.communicate(timeout=10)
        with patch("learn.training_revision", return_value="fixture"), patch(
                "learn.train", return_value={"status": "no-gain"}) as train:
            self.assertEqual(self.status(), "no-gain")
            self.assertEqual(self.status(), "already-attempted")
            train.assert_called_once()
        self.assertFalse(policy.finish(old, "active"))
        self.assertEqual(policy.remaining(), 48)
        self.today.return_value = DAY
        self.assertEqual(policy.remaining(), 47)

    def test_guard_releases_after_exception_and_refuses_symlinks(self):
        with self.assertRaisesRegex(RuntimeError, "fixture"):
            with policy.topic_guard("engineering", "coverage") as acquired:
                self.assertTrue(acquired)
                with policy.topic_guard("engineering", "coverage") as concurrent:
                    self.assertFalse(concurrent)
                raise RuntimeError("fixture")
        with policy.topic_guard("engineering", "coverage") as acquired:
            self.assertTrue(acquired)
        path = policy.topic_lock_path("engineering", "coverage")
        target = self.root / "target"
        target.touch()
        path.unlink()
        path.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "Invalid memory state file"):
            with policy.topic_guard("engineering", "coverage"):
                self.fail("Symlink accepted")
