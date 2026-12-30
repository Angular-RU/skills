import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/review-memory/scripts"))
import training_stats as stats
import learn
import providers
sys.path.pop(0)


class StatsTests(unittest.TestCase):
    def test_partial_usage_is_not_a_total(self):
        usage = stats.Usage()
        usage.add(dict(input_tokens=4, output_tokens=3, cache_creation_input_tokens=2, cache_read_input_tokens=1))
        self.assertEqual(usage.report()["total_tokens"], 10)
        for bad in (None, {}, dict(input_tokens=True, output_tokens=4), dict(input_tokens=-1, output_tokens=2)):
            usage.add(bad)
        self.assertEqual(usage.report()["known_tokens"], 10)
        self.assertEqual(usage.report()["measured_calls"], 1)
        self.assertIsNone(usage.report()["total_tokens"])

    def test_legacy_read_and_persistent_counters(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            self.assertIsNone(stats.read(path)["acceptance_pct"])
            self.assertFalse(path.exists())
            db = sqlite3.connect(path)
            self.addCleanup(db.close)
            db.execute("CREATE TABLE lessons(id INTEGER)")
            self.assertEqual(stats.read(path)["completed"], 0)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='training_metrics'").fetchone())
            for outcome in ("active", "active", "rejected", "no-gain", "already-reviewed", None):
                usage = stats.Usage()
                usage.add(dict(input_tokens=7, output_tokens=3) if outcome else None)
                stats.record(db, "message", "message-tone", outcome, usage)
            report = stats.read(path)
            self.assertEqual(report["acceptance_pct"], 40)
            self.assertEqual(report["outcomes"]["incomplete"], 1)
            self.assertEqual(report["known_tokens"], 50)
            self.assertIsNone(report["total_tokens"])

    def test_claude_usage_resets_between_calls(self):
        cli = providers.ClaudeCode("custom", "demo", "/fake")
        envelope = dict(is_error=False, subtype="success", result="{}", usage=dict(input_tokens=7, output_tokens=3))
        with patch("providers.subprocess.run", return_value=Mock(returncode=0, stdout=json.dumps(envelope))):
            cli("test", {})
            self.assertEqual(cli.last_usage, envelope["usage"])
        with patch("providers.subprocess.run", side_effect=OSError):
            with self.assertRaises(OSError):
                cli("test", {})
            self.assertIsNone(cli.last_usage)

    def test_ollama_usage(self):
        model = learn.Ollama("test")
        response = Mock(status=200)
        response.read.return_value = b'{"done":true,"response":"{}","prompt_eval_count":2,"eval_count":3}'
        with patch("learn.http.client.HTTPConnection") as client:
            client.return_value.getresponse.return_value = response
            model("test", {})
        self.assertEqual(model.last_usage, dict(input_tokens=2, output_tokens=3))
