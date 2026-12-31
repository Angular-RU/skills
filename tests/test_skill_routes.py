"""Every standalone entry must reach its local procedures."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1] / "skills"


class SkillRoutesTest(unittest.TestCase):
    def test_local_guides_reachable(self):
        for entry in ROOT.glob("*/SKILL.md"):
            with self.subTest(skill=entry.parent.name):
                pending, seen = [entry], set()
                while pending:
                    page = pending.pop()
                    if page in seen:
                        continue
                    seen.add(page)
                    self.assertTrue(page.is_file(), page)
                    for name in re.findall(r"\]\(([a-z0-9-]+\.md)\)", page.read_text(encoding="utf-8")):
                        pending.append(entry.parent / name)
                self.assertFalse(set(entry.parent.glob("*.md")) - seen)
                self.assertIn(entry.parent / "receipt.md", seen)

    def test_conditional_guards(self):
        for path, markers in {
            "leave-message/SKILL.md": ["scripts/style_gate.py", "PASS", "delivery.md"],
            "review-memory/SKILL.md": ["--read-only", "learning.md", "не вызывай обучение"],
            "sprint-retrospective/workflow.md": ["sources.md", "BLOCKED"],
            "execution-harness/run.md": ["NOT TESTED", "--approved"],
            "engineering-review-orchestrator/SKILL.md": ["REVIEW", "FIX", "proof.md", "report.md"],
        }.items():
            for marker in markers:
                self.assertIn(marker, (ROOT / path).read_text(encoding="utf-8"))
