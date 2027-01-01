import json
from pathlib import Path
import unittest


class HarnessPinTest(unittest.TestCase):
    def test_installer_matches_ci_and_documented_revision(self):
        root = Path(__file__).resolve().parents[1]
        pin = root / "skills/review-memory/scripts/harness2.json"
        revision = json.loads(pin.read_text(encoding="utf-8"))["revision"]
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        requirement = f"git+https://github.com/google-research/harness2.git@{revision}"
        for path in (".github/workflows/validate.yml", "docs/guide.md", "skills/review-memory/feedback.md"):
            with self.subTest(path=path):
                self.assertIn(requirement, (root / path).read_text(encoding="utf-8"))
