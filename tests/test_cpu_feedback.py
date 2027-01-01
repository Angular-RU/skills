import json
import unittest
from unittest.mock import patch

from evals.angular import gguf, repair, sandbox


class FeedbackTest(unittest.TestCase):
    def test_retry_on_compiler_error(self):
        case = dict(id="case", original="old", request="fix", imports="", expected="private")
        prompts = []
        def complete(messages):
            prompts.append(messages)
            return str(len(prompts)), {"total_tokens": 5}
        def check(task, code, image, *, feedback):
            feedback.extend(sandbox.diagnostics(
                b"probe.ts(2,1): error TS2322: hidden\nanswer.ts(3,7): error TS2304: secret\n"))
            return "TYPE_ERROR" if code != "3" else "PASS"
        with patch.object(sandbox, "run", check):
            report = repair.solve(case, complete, "id", attempts=5)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(len(prompts), 3)
        self.assertIn("TS2304 at answer.ts(3,7)", prompts[1][-1]["content"])
        self.assertNotRegex(json.dumps(prompts), "hidden|private|secret|probe.ts")
        self.assertNotIn("TS2304", json.dumps(report))
        with self.assertRaises(ValueError):
            repair.solve(case, complete, "id", attempts=6)
        result = repair.solve(case, lambda _: ("same", {}), "id", attempts=5, grade=lambda *_: "FAIL")
        self.assertEqual(len(result["attempts"]), 2)

    def test_registry(self):
        self.assertEqual(len({gguf.model(k) for k in gguf.MODELS}), 3)
        with self.assertRaises(KeyError):
            gguf.model("other")
