import json
import hashlib
import os
from datetime import date, timedelta
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import maintenance
import memory
import weekly
sys.path.pop(0)


class WeeklyTest(unittest.TestCase):
    def test_cli_acceptance_new_and_legacy_checkout(self):
        """Exercise the installed command line against both DB generations.

        The paired records below are public acceptance data, not model-quality
        results. The measured label only keeps that run separate in reporting.
        """
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as checkout:
            home = Path(home)
            checkout = Path(checkout)
            (checkout / ".git").mkdir()
            environment = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
            root = Path(__file__).resolve().parents[1]
            memory_cli = root / "skills/review-memory/scripts/memory.py"
            dashboard_cli = root / "skills/review-memory/scripts/dashboard.py"
            maintenance_cli = root / "skills/review-memory/scripts/maintenance.py"

            def run(script, *args, input_text=None):
                return subprocess.run(
                    [sys.executable, "-I", str(script), *args],
                    cwd=checkout, env=environment, text=True,
                    input=input_text, capture_output=True, check=False,
                )

            enabled = run(memory_cli, "enable")
            self.assertEqual(enabled.returncode, 0, enabled.stderr)
            proposed = run(
                memory_cli, "propose", "angular",
                input_text=json.dumps({"cue": "forms", "lesson": "validate state", "evidence": "public"}),
            )
            self.assertEqual(proposed.returncode, 0, proposed.stderr)
            self.assertEqual(run(memory_cli, "probe", "angular", "1", "sample-one", "gain").returncode, 0)
            self.assertEqual(run(memory_cli, "probe", "angular", "1", "sample-two", "control").returncode, 0)
            recalled = run(memory_cli, "recall", "angular", "--token-budget", "128")
            self.assertEqual(recalled.returncode, 0, recalled.stderr)
            self.assertEqual(json.loads(recalled.stdout)["token_budget"], 128)

            synthetic = run(dashboard_cli, "ab-start", "acceptance", "synthetic-event")
            self.assertEqual(synthetic.returncode, 0, synthetic.stderr)
            measured = run(dashboard_cli, "ab-start", "acceptance", "measured-event", "--kind", "measured")
            self.assertEqual(measured.returncode, 0, measured.stderr)
            order = json.loads(measured.stdout)
            score = {key: [value == "memory"] for key, value in order.items()}
            scored = run(dashboard_cli, "ab-score", "acceptance", "measured-event",
                         input_text=json.dumps(score))
            self.assertEqual(scored.returncode, 0, scored.stderr)
            synthetic_score = run(dashboard_cli, "ab-score", "acceptance", "synthetic-event",
                                  input_text=json.dumps({"A": [True], "B": [True]}))
            self.assertEqual(synthetic_score.returncode, 0, synthetic_score.stderr)
            conflict = run(dashboard_cli, "ab-score", "acceptance", "measured-event",
                           input_text=json.dumps({"A": [False], "B": [False]}))
            self.assertNotEqual(conflict.returncode, 0)

            # Weekly windows are [start, end) in UTC; move the completed
            # acceptance pair to the previous completed day, as production
            # maintenance does after a run finishes.
            key = hashlib.sha256(os.fsencode(checkout.resolve())).hexdigest()
            with sqlite3.connect(home / ".review-memory" / key / "memory.sqlite3") as db:
                db.execute("UPDATE quality_pairs SET day=?", ((date.today() - timedelta(days=1)).isoformat(),))

            report = run(maintenance_cli, "--all-enabled")
            self.assertEqual(report.returncode, 0, report.stderr)
            weekly_path = home / ".review-memory" / "weekly-latest.json"
            weekly_report = json.loads(weekly_path.read_text())
            by_kind = weekly_report["projects"][0]["ab"]["by_kind"]["acceptance"]
            self.assertEqual(by_kind["synthetic"]["pairs"], 1)
            self.assertEqual(by_kind["measured"]["pairs"], 1)
            self.assertNotIn("private", weekly_path.read_text())

            # A legacy checkout has no `source` column. It must remain readable
            # and must not be upgraded by a read/report operation.
            legacy = Path(tempfile.mkdtemp(dir=home))
            self.addCleanup(lambda: legacy.exists() and __import__("shutil").rmtree(legacy))
            (legacy / ".git").mkdir()
            key = hashlib.sha256(os.fsencode(legacy.resolve())).hexdigest()
            legacy_db_dir = home / ".review-memory" / key
            legacy_db_dir.mkdir(parents=True)
            legacy_db = legacy_db_dir / "memory.sqlite3"
            with sqlite3.connect(legacy_db) as db:
                db.executescript("""
                    CREATE TABLE lessons(
                        id INTEGER PRIMARY KEY, domain TEXT, cue TEXT, lesson TEXT,
                        evidence TEXT, state TEXT);
                    INSERT INTO lessons VALUES (1, 'message', 'old', 'secret', 'private', 'active');
                """)
            legacy_report = subprocess.run(
                [sys.executable, "-I", str(maintenance_cli), "--all-enabled"],
                cwd=legacy, env=environment, text=True, capture_output=True, check=False,
            )
            self.assertEqual(legacy_report.returncode, 0, legacy_report.stderr)
            self.assertNotIn("secret", weekly_path.read_text())
            with sqlite3.connect(legacy_db) as db:
                self.assertNotIn("source", {row[1] for row in db.execute("PRAGMA table_info(lessons)")})

            # A legacy database may still have learned_on. Reports must read it
            # without requiring the post-migration source column or leaking
            # lesson text from unsupported domains.
            with sqlite3.connect(legacy_db) as db:
                db.executescript("""
                    CREATE TABLE learned_on(id INTEGER PRIMARY KEY, day TEXT);
                    INSERT INTO learned_on VALUES (1, '2026-12-31');
                    INSERT INTO lessons VALUES (2, 'angular', 'old', 'legacy-public', 'active', 'active');
                    INSERT INTO learned_on VALUES (2, '2026-12-31');
                """)
            legacy_report = subprocess.run(
                [sys.executable, "-I", str(maintenance_cli), "--all-enabled"],
                cwd=legacy, env=environment, text=True, capture_output=True, check=False,
            )
            self.assertEqual(legacy_report.returncode, 0, legacy_report.stderr)
            report_text = weekly_path.read_text()
            self.assertIn("legacy-public", report_text)
            self.assertNotIn("secret", report_text)

    def test_selection(self):
        def row(text, score):
            return dict(source="model", lesson=text, trust=dict(score=score))

        short = row("abc", 60)
        cost = (len(json.dumps(short).encode()) + 4) // 3
        long = row("x" * 36, 90)
        self.assertEqual(memory.select_rules([long, short, short], 2 * cost), [short, short])
        self.assertEqual(memory.select_rules([long], 1), [])
        older = row("xyz", 85)
        chosen = memory.select_rules([short] * 6 + [older], 512)
        self.assertEqual(len(chosen), 5)
        self.assertIn(older, chosen)
        self.assertEqual(memory.select_rules([row("x" * 9, 60), short], cost * 2 - 1), [short])

    @patch("policy.day", return_value="2027-01-04")
    def test_window(self, day):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(memory.SCHEMA)
        window = weekly.period()
        self.assertEqual(window, ("2026-12-28", "2027-01-04"))
        self.assertEqual(weekly.summary(db, window)["active_rules"], [])
        db.executescript("""
            INSERT INTO lessons(domain,cue,lesson,evidence,state) VALUES
              ('angular','a','check','private','active'),('message','b','secret','private','active'),
              ('angular','c','legacy','private','active');
            CREATE TABLE training_days(day,status,runs);
            INSERT INTO training_days VALUES ('2026-12-27','active',1),('2026-12-28','active',2),
              ('2027-01-04','active',4);
        """)
        day.return_value = window[0]
        weekly.accepted(db, 1)
        weekly.accepted(db, 2)
        day.return_value = window[1]
        weekly.accepted(db, 1)
        report = weekly.summary(db, window)
        self.assertEqual(report["runs"], {"active": 2})
        self.assertEqual(len(report["active_rules"]), 2)
        with tempfile.TemporaryDirectory() as home, patch("policy.root", return_value=Path(home)):
            weekly.publish(window, [report])
            path = Path(home) / "weekly-latest.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("check", path.read_text())
            for value in ("private", "secret", "legacy"):
                self.assertNotIn(value, path.read_text())

    @patch("weekly.sys.platform", "darwin")
    @patch("weekly.subprocess.run")
    def test_refuses_foreign_commands_privileges_and_redirected_directories(self, run):
        content = maintenance.launch_agent()
        with tempfile.TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)):
            library = Path(home) / "Library"
            with self.assertRaisesRegex(ValueError, "bundled"):
                weekly.schedule(b"other command")
            with patch("weekly.os.getuid", return_value=0), self.assertRaisesRegex(ValueError, "elevated"):
                weekly.schedule(content)
            self.assertFalse(library.exists())
            target = Path(home) / "other"
            target.mkdir()
            library.symlink_to(target, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                weekly.schedule(content)
            self.assertFalse(list(target.iterdir()))
            library.unlink()
            library.mkdir()
            folder = library / "LaunchAgents"
            folder.mkdir()
            folder.chmod(0o777)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                weekly.schedule(content)
            folder.chmod(0o700)
            agent = folder / (weekly.LABEL + ".plist")
            agent.write_bytes(content)
            agent.chmod(0o666)
            with self.assertRaisesRegex(ValueError, "Different LaunchAgent"):
                weekly.schedule(content, remove=True)
            self.assertEqual(agent.read_bytes(), content)
            run.assert_not_called()

    @patch("weekly.sys.platform", "darwin")
    @patch("weekly.subprocess.run")
    def test_install_repeat_remove_and_failure(self, run):
        content = maintenance.launch_agent()
        run.side_effect = [Mock(returncode=n) for n in (1,0,0,0,0,0,1,1)]
        with tempfile.TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)):
            path = Path(home) / "Library/LaunchAgents" / (weekly.LABEL + ".plist")
            self.assertEqual(weekly.schedule(content), "installed")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(weekly.schedule(content), "installed")
            self.assertEqual(run.call_count, 4)
            self.assertEqual(weekly.schedule(content, True), "removed")
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                weekly.schedule(content)
            self.assertFalse(path.exists())
            path.write_bytes(b"foreign")
            with self.assertRaises(ValueError):
                weekly.schedule(content)
            self.assertEqual(path.read_bytes(), b"foreign")
