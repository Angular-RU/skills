import json
import unittest
from evals.run import agent, inspect_result, load_cases, snapshot


class BenchmarkTest(unittest.TestCase):
    def test_exact_mutations(self):
        cases = load_cases()
        self.assertEqual(len(cases), len({c["id"] for c in cases}))
        for case in cases:
            with self.subTest(case=case["id"]):
                original = snapshot(case, "original")
                mutant = snapshot(case, "mutant")
                self.assertEqual(set(original), set(mutant))
                self.assertEqual([p for p in original if original[p] != mutant[p]], [case["path"]])
                self.assertEqual(original[case["path"]].replace(case["before"], case["after"], 1), mutant[case["path"]])
                self.assertNotEqual(original[case["path"]], mutant[case["path"]])

    def test_agent_reads_and_does_not_expose_answer(self):
        case = load_cases()[0]
        path = case["path"]
        steps = iter([
            {"action": "read", "path": "../../benchmark.json"},
            {"action": "read", "path": path},
            {"action": "read", "path": "global/engineering-review-orchestrator/SKILL.md"},
            {"action": "finish", "report": "Итоги проверки", "findings": [
                {"path": path, "line": case["anchorLine"], "problem": "Причина", "impact": "Последствие", "fix": "Исправление"},
                {"path": path, "line": 999999, "problem": "x", "impact": "x", "fix": "x"},
            ]},
        ])
        def complete(messages):
            self.assertNotIn(case["expect"], json.dumps(messages, ensure_ascii=False))
            return json.dumps(next(steps)), {}
        result = agent(case, "mutant", True, complete)
        self.assertFalse(result["trace"][0]["ok"])
        self.assertTrue(result["trace"][1]["ok"])
        metrics = inspect_result(case, "mutant", result)
        self.assertEqual(metrics["invalid_locations_or_fields"], 1)
        self.assertEqual(metrics["anchor_candidates"], 1)
        self.assertTrue(metrics["orchestrator_read"])
        self.assertEqual(metrics["verdict"], "NEEDS_ADJUDICATION")

    def test_no_write_tool(self):
        with self.assertRaises(ValueError):
            agent(load_cases()[0], "original", False,
                  lambda _: ('{"action":"write","path":"x"}', {}))

    def test_step_limit(self):
        with self.assertRaises(RuntimeError):
            agent(load_cases()[0], "original", False,
                  lambda _: ('{"action":"list"}', {}))
