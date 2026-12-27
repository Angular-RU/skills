import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AngularReviewScopeTest(unittest.TestCase):
    def test_angular_skills_use_only_opted_in_memory_and_not_message_workflows(self):
        for name in ("angular-engineering-review", "angular-feature-development", "angular-typescript-refactoring",
                     "typescript-engineering-review", "engineering-review-orchestrator", "splincode-review"):
            with self.subTest(skill=name):
                content = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                for marker in ("review-memory", "recall", "--read-only recall", "--confirmed-user",
                               "Вложенные навыки recall не повторяют", "После основного ответа"):
                    self.assertIn(marker, content)
                self.assertNotIn("leave-message", content)

    def test_review_keeps_communication_and_memory_writes_outside_readonly_scope(self):
        content = (ROOT / "skills/angular-engineering-review/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("черновик только в текущем ответе", content)
        self.assertIn("Не публикуй комментарии", content)
        self.assertIn("ничего не записывай", content.lower())

    def test_remaining_review_skills_are_draft_only_and_use_guarded_memory(self):
        for name in ("angular-typescript-refactoring", "typescript-engineering-review",
                     "engineering-review-orchestrator", "splincode-review"):
            with self.subTest(skill=name):
                content = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("черновик только в текущем ответе", content)
                self.assertIn("Не публикуй комментарии и не отправляй сообщения", content)
                self.assertIn("ничего не записывай", content.lower())

    def test_review_dispatchers_use_scoped_local_evidence(self):
        orchestrator = (ROOT / "skills/engineering-review-orchestrator/SKILL.md").read_text()
        entry = (ROOT / "skills/splincode-review/SKILL.md").read_text()
        self.assertIn("Не читай сторонние обсуждения", orchestrator)
        self.assertIn("явно выбранные пользователем base/head", orchestrator)
        self.assertIn("Не загружай PR/MR обсуждения", entry)
        self.assertIn("engineering-review-orchestrator", entry)

    def test_feature_keeps_persistent_state_outside_task_scope(self):
        content = (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Не читай и не изменяй постоянное состояние других навыков, кроме разрешенного протокола review-memory", content)


if __name__ == "__main__":
    unittest.main()
