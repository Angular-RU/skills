import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "skills/agent-workflow-orchestrator/scripts/workflow.py"
spec = importlib.util.spec_from_file_location("adk_pilot", SCRIPT)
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

    def test_shared_claude_adapter_reports_unknown_usage_and_no_tools(self):
        response = {"subtype": "success", "is_error": False, "result": '{"draft":"Tuesday"}',
                    "usage": {"input_tokens": 10, "output_tokens": 2,
                              "cache_creation_input_tokens": 1, "cache_read_input_tokens": 3}}
        with patch("shutil.which", return_value="/trusted/claude"), patch(
                "subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=json.dumps(response))) as run:
            backend = pilot.claude_backend("claude", "sonnet")
            answer, usage = backend(pilot.WRITER, TASK)
        self.assertEqual(answer["draft"], "Tuesday")
        self.assertIsNone(usage)
        args, kwargs = run.call_args
        self.assertIn("--strict-mcp-config", args[0])
        self.assertIn("--no-session-persistence", args[0])
        self.assertEqual(args[0][args[0].index("--tools") + 1], "")
        self.assertNotIn("shell", kwargs)

    def test_codex_rejects_missing_completion(self):
        with self.assertRaises(ValueError):
            pilot.parse_codex('{"type":"item.completed","item":{"type":"agent_message","text":"{}"}}')


class SetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("adk_setup", SCRIPT.with_name("setup.py"))
        cls.setup_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.setup_module)

    def test_requires_approval_and_does_not_create(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "venv"
            with self.assertRaises(ValueError):
                self.setup_module.setup(root, False)
            self.assertFalse(root.exists())

    def test_existing_ready_is_reused(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(self.setup_module.sys, "version_info", (3, 12)), patch.object(self.setup_module, "probe", return_value=True), patch("subprocess.run") as run:
            self.setup_module.setup(Path(temp) / "venv", True)
            run.assert_not_called()

    def test_unmanaged_directory_not_modified(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(self.setup_module.sys, "version_info", (3, 12)), patch.object(self.setup_module, "probe", return_value=False):
            root = Path(temp) / "venv"
            root.mkdir()
            with self.assertRaises(ValueError):
                self.setup_module.setup(root, True)
            self.assertEqual(list(root.iterdir()), [])

    def test_install_uses_exact_adk_package_without_requirements_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "venv"
            setup = self.setup_module
            with patch.object(setup.sys, "version_info", (3, 12)), patch.object(
                    setup, "probe", side_effect=[False, True]), patch.object(
                    setup.venv, "EnvBuilder") as builder, patch("subprocess.run") as run:
                builder.return_value.create.side_effect = lambda path: path.mkdir()
                run.return_value.returncode = 0
                setup.setup(root, True)
            command = run.call_args.args[0]
            self.assertEqual(command[-1], "google-adk==2.17.1")
            self.assertNotIn("-r", command)
            self.assertEqual((root / ".adk-pilot-managed").read_text().strip(), "2.17.1")

    def test_missing_environment_status_no_subprocess(self):
        with tempfile.TemporaryDirectory() as temp, patch("subprocess.run") as run:
            self.assertFalse(self.setup_module.probe(Path(temp) / "venv"))
            run.assert_not_called()


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from google.adk import Workflow
        except ImportError:
            raise unittest.SkipTest("Install pinned ADK and run the integration job")

    def run_graph(self, answers, **kwargs):
        seen = []
        def backend(prompt, payload):
            seen.append((prompt, payload))
            return next(answers), USAGE
        report = asyncio.run(pilot.execute(TASK, backend, **kwargs))
        return report, seen

    def test_revise_then_finish_real_graph(self):
        answers = iter([{"draft": "Hello"}, {"approved": False, "findings": ["Missing Tuesday"]},
                        {"draft": "Hello Tuesday"}, {"approved": True, "findings": []}])
        report, seen = self.run_graph(answers)
        self.assertEqual(report["status"], "REVIEWED")
        self.assertEqual([c["role"] for c in report["calls"]], ["writer", "critic", "writer", "critic"])
        self.assertEqual(seen[2][1]["findings"], ["Missing Tuesday"])
        self.assertEqual(set(seen[3][1]), set(TASK) | {"draft"})
        self.assertEqual(report["quality_gate"], "NOT_RUN")

    def test_first_pass(self):
        report, _ = self.run_graph(iter([{"draft": "Tuesday"}, {"approved": True, "findings": []}]))
        self.assertEqual(report["rounds"], 1)
        self.assertEqual(len(report["calls"]), 2)
        self.assertEqual(report["status"], "REVIEWED")

    def test_limit_not_success(self):
        report, _ = self.run_graph(iter([{"draft": "Hello"}, {"approved": False, "findings": ["Missing Tuesday"]}]), rounds=1)
        self.assertEqual(report["status"], "LIMIT_REACHED")

    def test_baseline_not_reviewed(self):
        report, _ = self.run_graph(iter([{"draft": "Tuesday"}]), baseline=True)
        self.assertEqual(report["status"], "UNREVIEWED")
        self.assertEqual(len(report["calls"]), 1)

    def test_budget_stops_before_next_call(self):
        report, _ = self.run_graph(iter([{"draft": "Tuesday"}]), max_tokens=12)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(report["calls"]), 1)

    def test_budget_overrun_on_last_call_not_success(self):
        report, _ = self.run_graph(iter([{"draft": "Tuesday"}, {"approved": True, "findings": []}]), max_tokens=20)
        self.assertEqual(report["status"], "INCOMPLETE")

    def test_unknown_usage_with_budget(self):
        def backend(prompt, payload):
            return {"draft": "Tuesday"}, None
        report = asyncio.run(pilot.execute(TASK, backend, max_tokens=100))
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(report["calls"]), 1)

    def test_baseline_invalid_output_not_success(self):
        report, seen = self.run_graph(iter([{"draft": ""}]), baseline=True)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(seen), 1)

    def test_invalid_critic_not_success(self):
        report, _ = self.run_graph(iter([{"draft": "Tuesday"},
                                        {"approved": True, "findings": ["Contradiction"]}]))
        self.assertEqual(report["status"], "INCOMPLETE")

    def test_provider_failure_no_fallback(self):
        with patch.object(pilot, "draft_value", side_effect=ValueError("private marker")):
            report, seen = self.run_graph(iter([{"draft": "Tuesday"}]))
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(len(seen), 1)
        self.assertNotIn("private marker", json.dumps(report))


if __name__ == "__main__":
    unittest.main()
