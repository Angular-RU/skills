import json
from pathlib import Path
import sys
import unittest

from evals.angular import sandbox, repair


class SandboxTests(unittest.TestCase):
    def test_isolation_contract_is_explicit_and_redacted(self):
        argv = sandbox.command("case", Path("/fixture"), Path("/deps"), "pinned-image")

        self.assertEqual(argv[:4], ["docker", "run", "--rm", "--pull=never"])
        self.assertIn("--network=none", argv)
        self.assertIn("--user=65534:65534", argv)
        self.assertIn("--read-only", argv)
        self.assertIn("--cap-drop=ALL", argv)
        self.assertIn("--security-opt=no-new-privileges", argv)
        self.assertIn("--memory=768m", argv)
        self.assertIn("--memory-swap=768m", argv)
        self.assertIn("--cpus=1", argv)
        self.assertIn("--pids-limit=48", argv)
        self.assertIn("--ulimit", argv)
        self.assertIn("nofile=128:128", argv)
        self.assertNotIn("--env", argv)
        self.assertNotIn("--privileged", argv)

        mounts = [value for index, value in enumerate(argv) if argv[index - 1] == "--mount"]
        self.assertEqual(mounts, [
            "type=bind,source=/fixture,target=/work,readonly",
            "type=bind,source=/deps,target=/work/node_modules,readonly",
        ])

        # Repair traces are intentionally limited to public status and hashes.
        task = dict(id="public", original="old", imports="", request="fix",
                    expected="private-answer", probe="private-probe")
        result = repair.solve(task, lambda _: ("private-answer", {"total_tokens": 3}),
                              "pinned-image", attempts=1, grade=lambda *_: "FAIL")
        self.assertEqual(set(result), {"task", "status", "attempts", "image"})
        self.assertNotIn("private-answer", json.dumps(result))
        self.assertNotIn("private-probe", json.dumps(result))

    def test_body_edit_retry_and_untrusted_usage(self):
        task = dict(id="example", original="(g) => g.value", imports="", request="serialize")
        seen = []
        replies = iter(["g.missing();", "(g) => g.getRawValue()"])
        def grade(case, text, image):
            seen.append(text)
            return "TYPE_ERROR" if len(seen) == 1 else "PASS"
        result = repair.solve(task, lambda _: (next(replies), {"total_tokens": "private"}),
                              "image", grade=grade)
        self.assertEqual(seen, ["(g) => g.missing()", "(g) => g.getRawValue()"])
        self.assertEqual([a["edit"] for a in result["attempts"]], ["body", "expression"])
        self.assertNotIn("private", json.dumps(result))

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
