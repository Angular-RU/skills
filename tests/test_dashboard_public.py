import json
import math
from pathlib import Path
import unittest


class PublicReport(unittest.TestCase):
    def test_public_contract(self):
        data = json.loads((Path(__file__).resolve().parents[1] / "dashboard/results.json").read_text())
        self.assertTrue(data)
        self.assertEqual(len(data), len({r["model"] for r in data}))
        for run in data:
            self.assertEqual(set(run), {"model", "revision", "commit", "tasks", "run", "intervals"})
            self.assertRegex(run["model"], r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
            for key in ("commit", "revision"):
                self.assertRegex(run[key], r"^[a-f0-9]{40}$")
            self.assertIs(type(run["run"]), int)
            self.assertGreater(run["run"], 0)
            size = len(run["tasks"])
            self.assertIn(size, (30, 40, 50, 100))
            self.assertEqual(len({t["task"] for t in run["tasks"]}), size)
            self.assertEqual([t["task"] for t in run["tasks"]], [t["task"] for t in data[0]["tasks"]])
            self.assertEqual(set(run["intervals"]), {"baseline", "angular"})
            for control, stats in run["intervals"].items():
                self.assertEqual(set(stats), {"wins", "losses", "ties", "delta_pp", "bootstrap95_pp"})
                self.assertEqual(stats["wins"] + stats["losses"] + stats["ties"], size * 3)
                delta = sum(t["checks"]["angular-ru"]["passed"] - t["checks"][control]["passed"]
                            for t in run["tasks"])
                self.assertEqual(stats["wins"] - stats["losses"], delta)
                self.assertEqual(stats["delta_pp"], round(100 * delta / (size * 3), 2))
                lo, hi = stats["bootstrap95_pp"]
                self.assertTrue(-100 <= lo <= hi <= 100)
            for t in run["tasks"]:
                self.assertEqual(set(t), {"task", "checks", "attempts"})
                self.assertRegex(t["task"], r"^[a-z0-9-]+$")
                self.assertEqual(set(t["checks"]), {"angular", "angular-ru", "baseline"})
                for check in t["checks"].values():
                    self.assertEqual(set(check), {"passed", "tokens"})
                    self.assertIn(check["passed"], range(4))
                self.assertIn(len(t["attempts"]), (1, 2))
                for a in t["attempts"]:
                    self.assertEqual(set(a), {"status", "edit", "tokens", "seconds"})
                    self.assertIn(a["edit"], {"expression", "identifier", "body"})
                    self.assertIn(a["status"], "PASS FAIL TYPE_ERROR RUNTIME_ERROR TIMEOUT OUTPUT_LIMIT INVALID".split())
                    self.assertTrue(math.isfinite(a["seconds"]) and a["seconds"] >= 0)
                for record in [*t["checks"].values(), *t["attempts"]]:
                    self.assertIs(type(record["tokens"]), int)
                    self.assertGreaterEqual(record["tokens"], 0)
