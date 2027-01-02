import unittest

from evals.angular.learning import summarize, validate


def record(
    experiment="qwen-to-deepseek",
    model="deepseek",
    framework="angular-22.2.6",
    status="complete",
    authorization="local-public",
    successful_fixes=2,
    memory_framework=None,
):
    digest = "a" * 64
    return {
        "experiment": experiment,
        "model": model,
        "authorization": authorization,
        "model_revision": "deepseek-rev-1",
        "framework_version": framework,
        "skill_revision": "skills-main-sha",
        "suite": "angular-public-30",
        "memory": {
            "digest": digest,
            "framework_version": memory_framework or framework,
        },
        "paired": {
            "trials": 3,
            "baseline_success": 1,
            "candidate_success": successful_fixes,
            "same_prompts": True,
            "same_tools": True,
        },
        "feedback": [{
            "reviewer": "reviewer-1",
            "independent": True,
            "decision": "accept",
            "evidence": ["public-result.json"],
        }],
        "tokens": 1000,
        "successful_fixes": successful_fixes,
        "status": status,
        "blocked_reason": "model unavailable" if status == "blocked" else None,
        "transfer": {
            "source_model": "qwen",
            "target_model": model,
            "same_memory_digest": True,
            "memory_digest": digest,
        },
    }


class LearningEvidenceTest(unittest.TestCase):
    def test_validates_frozen_transfer_and_cost(self):
        result = validate(record())
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["version_valid"])
        self.assertEqual(result["causal"]["delta"], 1)
        self.assertEqual(result["tokens_per_successful_fix"], 500)

    def test_requires_same_memory_for_transfer(self):
        item = record()
        item["transfer"]["memory_digest"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "memory mismatch"):
            validate(item)

    def test_rejects_rating_without_independent_evidence(self):
        item = record()
        item["feedback"][0]["independent"] = False
        with self.assertRaisesRegex(ValueError, "independent"):
            validate(item)

    def test_requires_three_matched_trials(self):
        item = record()
        item["paired"]["trials"] = 2
        with self.assertRaisesRegex(ValueError, "three paired"):
            validate(item)

    def test_marks_framework_change_as_invalidated(self):
        result = validate(record(memory_framework="angular-21"))
        self.assertFalse(result["version_valid"])
        summary = summarize([record(memory_framework="angular-21")])
        self.assertEqual(summary["status"], "INCOMPLETE")
        self.assertEqual(summary["version_invalidated"], ["qwen-to-deepseek"])

    def test_keeps_blocked_models_out_of_success_claims(self):
        result = summarize([record(status="blocked", authorization="blocked")])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["blocked"], ["qwen-to-deepseek"])
        self.assertTrue(result["ratings_are_separate"])

    def test_does_not_hide_zero_success_cost(self):
        result = summarize([record(successful_fixes=0)])
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["missing_cost"], ["qwen-to-deepseek"])


if __name__ == "__main__":
    unittest.main()
