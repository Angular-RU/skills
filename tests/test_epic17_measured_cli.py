import json
import os
from datetime import date, timedelta
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


class Epic17MeasuredCliTest(unittest.TestCase):
    """Keep an actual CLI pair separate from synthetic and model-quality results."""

    def test_measured_pair_uses_two_cli_observations(self):
        repo = Path(__file__).resolve().parents[1]
        memory_cli = repo / "skills/review-memory/scripts/memory.py"
        dashboard_cli = repo / "skills/review-memory/scripts/dashboard.py"
        maintenance_cli = repo / "skills/review-memory/scripts/maintenance.py"

        with tempfile.TemporaryDirectory() as home_name, tempfile.TemporaryDirectory() as checkout_name:
            home = Path(home_name)
            checkout = Path(checkout_name)
            (checkout / ".git").mkdir()
            env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home),
                   "PYTHONDONTWRITEBYTECODE": "1"}

            def run(script, *args, input_text=None):
                result = subprocess.run(
                    [sys.executable, "-I", str(script), *args],
                    cwd=checkout, env=env, input=input_text,
                    text=True, capture_output=True, check=True,
                )
                return json.loads(result.stdout)

            baseline = run(memory_cli, "recall", "angular", "--token-budget", "128")
            self.assertFalse(baseline["enabled"])
            self.assertEqual(baseline["lessons"], [])

            run(memory_cli, "enable")
            run(
                memory_cli,
                "propose",
                "angular",
                "--confirmed-user",
                input_text=json.dumps({
                    "cue": "public forms fixture",
                    "lesson": "Keep the control value during reset",
                    "evidence": "Public CLI acceptance fixture",
                }),
            )
            assisted = run(memory_cli, "recall", "angular", "--token-budget", "128")
            self.assertTrue(assisted["enabled"])
            self.assertEqual(len(assisted["lessons"]), 1)

            order = run(dashboard_cli, "ab-start", "epic17", "cli-pair",
                        "--kind", "measured")
            vectors = {
                "baseline": [bool(baseline["lessons"])],
                "memory": [bool(assisted["lessons"])],
            }
            score = {side: vectors[label] for side, label in order.items()}
            run(
                dashboard_cli,
                "ab-score",
                "epic17",
                "cli-pair",
                input_text=json.dumps(score),
            )

            database = next((home / ".review-memory").rglob("memory.sqlite3"))
            with sqlite3.connect(database) as db:
                db.execute(
                    "UPDATE quality_pairs SET day=? WHERE suite=? AND event=?",
                    ((date.today() - timedelta(days=1)).isoformat(), "epic17", "cli-pair"),
                )
                db.commit()

            result = run(maintenance_cli, "--all-enabled")
            self.assertIn(result[0]["status"], {"done", "not-due"})
            report = json.loads((home / ".review-memory" / "weekly-latest.json").read_text())
            measured = report["projects"][0]["ab"]["by_kind"]["epic17"]["measured"]
            self.assertEqual(
                (measured["pairs"], measured["wins"], measured["losses"]),
                (1, 1, 0),
            )
            self.assertNotIn("control value", (home / ".review-memory" / "weekly-latest.json").read_text())


if __name__ == "__main__":
    unittest.main()
