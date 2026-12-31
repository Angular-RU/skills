import json
from pathlib import Path
import sys
import unittest

from evals.angular import sandbox, repair


class SandboxTests(unittest.TestCase):
    def test_limits_and_redaction(self):
        argv = sandbox.command("case", Path("/fixture"), Path("/deps"), "image")
        for flag in ("--network=none", "--cap-drop=ALL", "--read-only", "--pids-limit=48",
                     "--security-opt=no-new-privileges", "--user=65534:65534", "--memory=768m"):
            self.assertIn(flag, argv)
        self.assertEqual(sum(x.endswith(",readonly") for x in argv), 2)
        self.assertNotIn("--env", argv)
        for code, expected in [("print('x'*40000)", "OUTPUT_LIMIT"), ("import time; time.sleep(5)", "TIMEOUT")]:
            self.assertEqual(sandbox.bounded([sys.executable, "-c", code], 1), (expected, None))
        self.assertEqual(sandbox.grade(b'[1]', [True]), "FAIL")
        self.assertEqual(sandbox.grade(b'PASS', [True]), "INVALID")
        self.assertEqual(sandbox.run({}, "foo", "test", deps=Path("/missing")), "BLOCKED")

    def test_retry_never_reveals_expected_or_records_source(self):
        task = dict(id="abc", original="old", imports="api", request="fix", expected="hidden",
                    probe="private", solution="secret")
        outcomes = iter(["FAIL", "PASS"])
        calls = []
        def complete(messages):
            calls.append(messages)
            return "private_answer", {"total_tokens": 13}
        result = repair.solve(task, complete, "image", grade=lambda *_: next(outcomes))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(calls), 2)
        for marker in ("hidden", "secret", "private_answer"):
            self.assertNotIn(marker, json.dumps(result))
            self.assertNotIn(marker, json.dumps(calls[0]))
        self.assertIn("FAIL", calls[1][-1]["content"])
        self.assertEqual(len(repair.solve(task, complete, "image", grade=lambda *_: "TIMEOUT")["attempts"]), 1)
