import json
import unittest
from unittest.mock import patch

from evals.angular.local_model import benchmark


class LocalModelTest(unittest.TestCase):
    @patch("evals.angular.local_model.repair.solve", return_value={"status": "FAIL"})
    def test_comparison_preserves_negative_results(self, solve):
        task = dict(id="fixture", request="task", candidates=["original", "fixed", "other"])
        prompts = []
        def complete(messages, limit):
            prompts.append(messages[1]["content"])
            return "invalid secret response", {"total_tokens": 4}
        skills = {"baseline": "", "angular": "a", "angular-ru": "b"}
        report = benchmark(task, skills, complete, "id")
        self.assertEqual(len(prompts), 3)
        self.assertEqual(len(set(prompts)), 1)
        self.assertEqual([r["status"] for r in report["selection"]], ["INVALID"] * 3)
        self.assertNotIn("secret", json.dumps(report))
        self.assertEqual(report["repair"]["status"], "FAIL")

    def test_generated_identifier_preserves_the_project_signature(self):
        from evals.angular.repair import solve
        task = dict(id="sample", request="task", original="(load) => first(load)",
                    imports="import {first, second} from 'rxjs';")
        seen = []
        def grade(case, text, image):
            seen.append(text)
            return "PASS"
        result = solve(task, lambda _: ('{"operator":"second"}', {}), "image", grade=grade)
        self.assertEqual(seen, ["(load) => second(load)"])
        self.assertEqual(result["attempts"][0]["edit"], "identifier")
