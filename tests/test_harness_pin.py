import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/review-memory/scripts"))
import learn
sys.path.pop(0)


class HarnessPinTest(unittest.TestCase):
    def test_installer_matches_ci_and_documented_revision(self):
        root = ROOT
        revision = learn.HARNESS_REVISION
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        requirement = f"git+https://github.com/google-research/harness2.git@{revision}"
        for path in (".github/workflows/validate.yml", "docs/guide.md", "skills/review-memory/feedback.md"):
            with self.subTest(path=path):
                self.assertIn(requirement, (root / path).read_text(encoding="utf-8"))

    def test_rejects_missing_ambiguous_or_untrusted_pins(self):
        prefix = "`python -m pip install --no-deps git+https://github.com/google-research/harness2.git@"
        valid = prefix + "a" * 40 + "`"
        self.assertEqual(learn.parse_harness_pin(valid), "a" * 40)
        for value in ("", prefix + "main`", valid[:-1] + "f`", valid[:-1] + "#extra`",
                      valid.replace("github.com", "example.org"), valid + "\n" + valid):
            with self.subTest(value=value), self.assertRaises(ValueError):
                learn.parse_harness_pin(value)
