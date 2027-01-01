import json
import os
from pathlib import Path
import hashlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import experiment
import maintenance
import memory
import weekly
sys.path.pop(0)


class Epic17WeeklyAcceptanceTest(unittest.TestCase):
    def test_weekly_period_uses_utc_calendar_boundary(self):
        just_before_utc_midnight = datetime(2027, 1, 1, 23, 59, tzinfo=timezone.utc)
        just_after_local_midnight = datetime(
            2027, 1, 2, 3, 1, tzinfo=timezone(timedelta(hours=3))
        )
        self.assertEqual(
            weekly.period(just_before_utc_midnight), ("2026-12-25", "2027-01-01")
        )
        self.assertEqual(
            weekly.period(just_after_local_midnight), ("2026-12-26", "2027-01-02")
        )

    def test_installed_cli_new_database_and_explicit_budget_override(self):
        repo = Path(__file__).resolve().parents[1]
        script = repo / "skills/review-memory/scripts/memory.py"
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as checkout:
            checkout_path = Path(checkout)
            (checkout_path / ".git").mkdir()
            env = {**os.environ, "HOME": home, "PYTHONDONTWRITEBYTECODE": "1"}

            def cli(*args, input_text=None):
                return subprocess.run(
                    [sys.executable, "-I", str(script), *args],
                    cwd=checkout_path,
                    env=env,
                    input=input_text,
                    text=True,
                    capture_output=True,
                    check=True,
                )

            cli("enable")
            cli(
                "propose",
                "angular",
                "--confirmed-user",
                input_text=json.dumps(
                    {
                        "cue": "forms reset",
                        "lesson": "Preserve the control value during reset",
                        "evidence": "Harness synthetic control",
                    }
                ),
            )
            result = json.loads(cli("recall", "angular", "--token-budget", "64").stdout)
            self.assertEqual(result["token_budget"], 64)
            self.assertEqual(len(result["lessons"]), 1)
            self.assertTrue((Path(home) / ".review-memory").is_dir())

    def test_utc_window_and_private_report_for_new_and_legacy_checkouts(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home) / ".review-memory"
            project = Path(home) / "new-checkout"
            (project / ".git").mkdir(parents=True)
            key = hashlib.sha256(os.fsencode(project.resolve())).hexdigest()
            folder = root / key
            folder.mkdir(parents=True)
            db_path = folder / "memory.sqlite3"

            with sqlite3.connect(db_path) as db:
                db.executescript(memory.SCHEMA)
                db.execute(
                    "INSERT INTO lessons(domain,cue,lesson,evidence,state,source) "
                    "VALUES('angular','boundary','private lesson','private evidence','active','model')"
                )
                db.execute("CREATE TABLE training_days(day,status,runs)")
                db.execute("INSERT INTO training_days VALUES('2026-12-27','active',9)")
                db.execute("INSERT INTO training_days VALUES('2026-12-28','active',2)")
                db.commit()

            with patch("policy.root", return_value=root), patch(
                "policy.day", return_value="2027-01-04"
            ):
                window = weekly.period()
                self.assertEqual(window, ("2026-12-28", "2027-01-04"))
                result = maintenance.run_all(window)

            self.assertEqual(result[0]["status"], "done")
            report = (root / "weekly-latest.json").read_text(encoding="utf-8")
            self.assertIn("2026-12-28", report)
            self.assertNotIn("private evidence", report)
            self.assertNotIn("private lesson", report)

            legacy = Path(home) / "legacy-checkout"
            (legacy / ".git").mkdir(parents=True)
            legacy_key = hashlib.sha256(os.fsencode(legacy.resolve())).hexdigest()
            legacy_folder = root / legacy_key
            legacy_folder.mkdir()
            with sqlite3.connect(legacy_folder / "memory.sqlite3") as db:
                db.execute(
                    "CREATE TABLE lessons(id INTEGER PRIMARY KEY, domain TEXT, cue TEXT, "
                    "lesson TEXT, evidence TEXT, state TEXT)"
                )
                db.execute(
                    "INSERT INTO lessons VALUES(1,'angular','old','legacy secret','private','active')"
                )
                db.commit()

            with patch("policy.root", return_value=root), patch(
                "policy.day", return_value="2027-01-04"
            ):
                legacy_result = maintenance.run_all(weekly.period())

            self.assertIn("legacy", [row["status"] for row in legacy_result])
            report = (root / "weekly-latest.json").read_text(encoding="utf-8")
            self.assertNotIn("legacy secret", report)

    def test_pair_replay_is_idempotent_and_conflicts_are_rejected(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch("policy.day", return_value="2027-01-04"):
            labels = experiment.start(db, "acceptance", "same-event")
            first = {"A": [True, False], "B": [True, False]}
            experiment.score(db, "acceptance", "same-event", first)
            experiment.score(db, "acceptance", "same-event", first)
            with self.assertRaises(ValueError):
                experiment.score(
                    db,
                    "acceptance",
                    "same-event",
                    {"A": [False, False], "B": [True, False]},
                )
        self.assertEqual(set(labels), {"A", "B"})

    def test_measured_pair_is_separate_from_synthetic_checks(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch("policy.day", return_value="2027-01-04"):
            experiment.start(db, "acceptance", "synthetic-event", "synthetic")
            experiment.score(db, "acceptance", "synthetic-event", {"A": [True], "B": [True]})
            order = experiment.start(db, "acceptance", "measured-event", "measured")
            # Results from one matched public-fixture run, not a model score.
            experiment.score(db, "acceptance", "measured-event", {
                key: [value == "memory"] for key, value in order.items()
            })

        result = weekly.summary(db, ("2026-12-28", "2027-01-05"))["ab"]
        self.assertEqual(result["acceptance"]["pairs"], 2)
        self.assertEqual(result["by_kind"]["acceptance"]["synthetic"]["pairs"], 1)
        measured = result["by_kind"]["acceptance"]["measured"]
        self.assertEqual((measured["pairs"], measured["wins"], measured["losses"]), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
