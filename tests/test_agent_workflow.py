import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "skills/agent-workflow-orchestrator/scripts/workflow.py"
spec = importlib.util.spec_from_file_location("writer_critic_pilot", SCRIPT)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
TASK = {"task": "Write a short notice", "criteria": ["Mention Tuesday"], "evidence": ""}
USAGE = {"input": 10, "output": 2, "cache_read": 0, "cache_write": None}


class ContractTests(unittest.TestCase):
    def test_input_requires_criteria(self):
        with self.assertRaises(ValueError):
            pilot.task_input(json.dumps({**TASK, "criteria": []}))

    def test_inconsistent_verdict_fails(self):
        with self.assertRaises(ValueError):
            pilot.review_value({"approved": True, "findings": ["missing requirement"]})

    def test_codex_usage_counts_cache_once(self):
        events = [
            {"type": "item.completed", "item": {"type": "agent_message", "text": '{"draft":"Tuesday"}'}},
            {"type": "turn.completed", "usage": {"input_tokens": 20, "cached_input_tokens": 10, "output_tokens": 2}},
        ]
        answer, usage = pilot.parse_codex("\n".join(map(json.dumps, events)))
        self.assertEqual(answer, {"draft": "Tuesday"})
        self.assertEqual(usage["input"], 20)
        self.assertEqual(usage["cache_read"], 10)

    def test_claude_usage_adds_cache(self):
        raw = {"input_tokens": 10, "output_tokens": 2,
               "cache_read_input_tokens": 8, "cache_creation_input_tokens": 4}
        self.assertEqual(pilot.normalize_usage(raw, "claude")["input"], 22)
        self.assertIsNone(pilot.normalize_usage({}, "claude"))

    def test_codex_rejects_tool_activity(self):
        with self.assertRaises(ValueError):
            pilot.parse_codex('{"type":"item.started","item":{"type":"command_execution"}}')

    def test_shared_claude_adapter_reports_measured_usage_and_no_tools(self):
        response = {"subtype": "success", "is_error": False, "result": '{"draft":"Tuesday"}',
                    "usage": {"input_tokens": 10, "output_tokens": 2,
                              "cache_creation_input_tokens": 1, "cache_read_input_tokens": 3}}
        with patch("shutil.which", return_value="/trusted/claude"), patch(
                "subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=json.dumps(response))) as run:
            backend = pilot.claude_backend("claude", "sonnet")
            answer, usage = backend(pilot.WRITER, TASK)
        self.assertEqual(answer["draft"], "Tuesday")
        self.assertEqual(usage, {"input": 14, "output": 2, "cache_read": 3, "cache_write": 1})
        args, kwargs = run.call_args
        self.assertIn("--strict-mcp-config", args[0])
        self.assertIn("--no-session-persistence", args[0])
        self.assertEqual(args[0][args[0].index("--tools") + 1], "")
        self.assertNotIn("shell", kwargs)

    def test_missing_adapter_usage_stays_unknown(self):
        response = {"subtype": "success", "is_error": False, "result": '{"draft":"Tuesday"}'}
        with patch("shutil.which", return_value="/trusted/claude"), patch(
                "subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=json.dumps(response))):
            _, usage = pilot.claude_backend("claude", "sonnet")(pilot.WRITER, TASK)
        self.assertIsNone(usage)

    def test_codex_rejects_missing_completion(self):
        with self.assertRaises(ValueError):
            pilot.parse_codex('{"type":"item.completed","item":{"type":"agent_message","text":"{}"}}')


class WorkflowTests(unittest.TestCase):
    def run_workflow(self, answers, **kwargs):
        seen = []
        def backend(prompt, payload):
            seen.append((prompt, payload))
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer, USAGE
        report = pilot.execute(TASK, backend, **kwargs)
        return report, seen

    def test_revise_then_finish(self):
        answers = iter([{"draft": "Hello"}, {"approved": False, "findings": ["Missing Tuesday"]},
                        {"draft": "Hello Tuesday"}, {"approved": True, "findings": []}])
        report, seen = self.run_workflow(answers)
        self.assertEqual(report["status"], "REVIEWED")
        self.assertEqual([c["role"] for c in report["calls"]], ["writer", "critic", "writer", "critic"])
        self.assertEqual(seen[0], (pilot.WRITER, {**TASK, "previous_draft": None, "findings": []}))
        self.assertEqual(seen[1], (pilot.CRITIC, {**TASK, "draft": "Hello"}))
        self.assertEqual(seen[2], (pilot.WRITER, {**TASK, "previous_draft": "Hello",
                                                 "findings": ["Missing Tuesday"]}))
        self.assertEqual(seen[3], (pilot.CRITIC, {**TASK, "draft": "Hello Tuesday"}))
        self.assertEqual(set(seen[3][1]), set(TASK) | {"draft"})
        self.assertEqual(report["quality_gate"], "NOT_RUN")

    def test_first_pass(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"}, {"approved": True, "findings": []}]))
        self.assertEqual(report["rounds"], 1)
        self.assertEqual(len(report["calls"]), 2)
        self.assertEqual(report["status"], "REVIEWED")

    def test_limit_not_success(self):
        report, _ = self.run_workflow(iter([{"draft": "Hello"}, {"approved": False, "findings": ["Missing Tuesday"]}]), rounds=1)
        self.assertEqual(report["status"], "LIMIT_REACHED")
        self.assertEqual(report["draft"], "Hello")
        self.assertEqual(report["findings"], ["Missing Tuesday"])
        self.assertEqual(len(report["calls"]), 2)

    def test_baseline_not_reviewed(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"}]), baseline=True)
        self.assertEqual(report["status"], "UNREVIEWED")
        self.assertEqual(len(report["calls"]), 1)

    def test_budget_stops_before_next_call(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"}]), max_tokens=12)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(report["calls"]), 1)
        self.assertEqual(report["draft"], "Tuesday")
        self.assertEqual(report["error_type"], "ValueError")

    def test_budget_overrun_on_last_call_not_success(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"}, {"approved": True, "findings": []}]), max_tokens=20)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["error_type"], "TokenBudgetExceeded")
        self.assertEqual(report["draft"], "Tuesday")

    def test_exact_budget_at_completion_is_allowed(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"},
                                            {"approved": True, "findings": []}]), max_tokens=24)
        self.assertEqual(report["status"], "REVIEWED")

    def test_unknown_usage_with_budget(self):
        def backend(prompt, payload):
            return {"draft": "Tuesday"}, None
        report = pilot.execute(TASK, backend, max_tokens=100)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(report["calls"]), 1)

    def test_baseline_invalid_output_not_success(self):
        report, seen = self.run_workflow(iter([{"draft": ""}]), baseline=True)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(seen), 1)

    def test_invalid_critic_not_success(self):
        report, _ = self.run_workflow(iter([{"draft": "Tuesday"},
                                        {"approved": True, "findings": ["Contradiction"]}]))
        self.assertEqual(report["status"], "INCOMPLETE")

    def test_writer_failure_no_fallback(self):
        report, seen = self.run_workflow(iter([TimeoutError("private marker")]))
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["error_type"], "TimeoutError")
        self.assertIsNone(report["draft"])
        self.assertEqual(len(seen), 1)
        self.assertEqual(set(report["calls"][0]), {"role", "usage", "elapsed_ms"})
        self.assertIsNone(report["calls"][0]["usage"])
        self.assertIsInstance(report["calls"][0]["elapsed_ms"], int)
        self.assertNotIn("private marker", json.dumps(report))

    def test_revision_failure_preserves_previous_draft_and_findings(self):
        report, seen = self.run_workflow(iter([
            {"draft": "Hello"}, {"approved": False, "findings": ["Missing Tuesday"]},
            ValueError("private marker"),
        ]))
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["error_type"], "ValueError")
        self.assertEqual(report["draft"], "Hello")
        self.assertEqual(report["findings"], ["Missing Tuesday"])
        self.assertEqual(len(seen), 3)
        self.assertNotIn("private marker", json.dumps(report))

    def test_critic_failure_preserves_draft_no_fallback(self):
        report, seen = self.run_workflow(iter([{"draft": "Tuesday"}, RuntimeError("private marker")]))
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["error_type"], "RuntimeError")
        self.assertEqual(report["draft"], "Tuesday")
        self.assertEqual(len(seen), 2)
        self.assertNotIn("private marker", json.dumps(report))

    def test_unknown_usage_on_final_call_is_incomplete(self):
        answers = iter([({"draft": "Tuesday"}, USAGE),
                        ({"approved": True, "findings": []}, None)])
        report = pilot.execute(TASK, lambda *_: next(answers), max_tokens=100)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["error_type"], "TokenUsageUnavailable")
        self.assertEqual(report["draft"], "Tuesday")
        self.assertEqual(len(report["calls"]), 2)

    def test_three_round_limit(self):
        answers = iter([{"draft": "Hello"},
                        {"approved": False, "findings": ["Missing Tuesday"]}] * 3)
        report, seen = self.run_workflow(answers, rounds=3)
        self.assertEqual(report["status"], "LIMIT_REACHED")
        self.assertEqual(report["rounds"], 3)
        self.assertEqual(len(seen), 6)
        self.assertEqual(len(report["calls"]), 6)


if __name__ == "__main__":
    unittest.main()
