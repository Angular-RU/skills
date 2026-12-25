import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AngularReviewScopeTest(unittest.TestCase):
    def test_angular_skills_do_not_invoke_separate_memory_or_message_workflows(self):
        for name in ("angular-engineering-review", "angular-feature-development", "angular-typescript-refactoring",
                     "typescript-engineering-review", "engineering-review-orchestrator", "splincode-review"):
            with self.subTest(skill=name):
                content = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                for invocation in ("review-memory", "recall angular", "memory.py", "learn.py", "leave-message"):
                    self.assertNotIn(invocation, content)

    def test_review_keeps_communication_and_memory_outside_implicit_scope(self):
        content = (ROOT / "skills/angular-engineering-review/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("черновик только в текущем ответе", content)
        self.assertIn("Не публикуй комментарии", content)
        self.assertIn("не обращайся к долговременной памяти", content.lower())

    def test_remaining_review_skills_are_draft_only_and_do_not_orchestrate_memory(self):
        for name in ("angular-typescript-refactoring", "typescript-engineering-review",
                     "engineering-review-orchestrator", "splincode-review"):
            with self.subTest(skill=name):
                content = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("черновик только в текущем ответе", content)
                self.assertIn("Не публикуй комментарии и не отправляй сообщения", content)
                self.assertIn("не обращайся к долговременной памяти", content.lower())

    def test_review_dispatchers_use_scoped_local_evidence(self):
        orchestrator = (ROOT / "skills/engineering-review-orchestrator/SKILL.md").read_text()
        entry = (ROOT / "skills/splincode-review/SKILL.md").read_text()
        self.assertIn("Не читай сторонние обсуждения", orchestrator)
        self.assertIn("явно выбранные пользователем base/head", orchestrator)
        self.assertIn("Не загружай PR/MR обсуждения", entry)
        self.assertIn("engineering-review-orchestrator", entry)

    def test_feature_keeps_persistent_state_outside_task_scope(self):
        content = (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Не читай и не изменяй постоянное состояние других навыков", content)


if __name__ == "__main__":
    unittest.main()
