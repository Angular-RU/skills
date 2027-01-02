"""Regression tests for the public historical replay manifest contract."""
import unittest
from unittest.mock import patch

from evals.angular import historical


class HistoricalManifestTest(unittest.TestCase):
    def test_manifest_has_unique_ids_and_required_public_metadata(self):
        data = historical.load()
        entries = data["entries"]
        self.assertEqual(len(entries), 6)
        self.assertEqual(len({entry["id"] for entry in entries}), len(entries))
        for entry in entries:
            for key in ("id", "repository", "license", "path", "message", "contract", "before", "after"):
                self.assertTrue(entry[key].strip(), key)

    def test_duplicate_or_incomplete_entry_is_rejected(self):
        data = historical.load()
        duplicate = dict(data["entries"][0])
        with patch.object(historical, "MANIFEST") as manifest:
            manifest.read_text.return_value = __import__("json").dumps(
                {**data, "entries": [data["entries"][0], duplicate]}
            )
            with self.assertRaisesRegex(ValueError, "unique"):
                historical.load()

        incomplete = dict(data["entries"][0])
        incomplete.pop("contract")
        with patch.object(historical, "MANIFEST") as manifest:
            manifest.read_text.return_value = __import__("json").dumps(
                {**data, "entries": [incomplete]}
            )
            with self.assertRaisesRegex(ValueError, "missing: contract"):
                historical.load()


if __name__ == "__main__":
    unittest.main()
