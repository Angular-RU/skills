import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/leave-message/scripts/mcp_gate.py"


class BridgeTests(unittest.TestCase):
    def test_real_stdio_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "policy.json"
            config.write_text(json.dumps({"post": {"field": "text", "profile": "ru-colleague",
                                                    "fixed": {"channel": "test"}}}))
            log = Path(tmp) / "calls"
            server = ("import sys,json\nfor line in sys.stdin:\n"
                      " open(sys.argv[1], 'a').write(line)\n"
                      " print(json.dumps(dict(jsonrpc='2.0',id=json.loads(line)['id'],result={})),flush=True)")
            def call(i, text, name="post", **extra):
                return json.dumps(dict(jsonrpc="2.0", id=i, method="tools/call",
                                       params=dict(name=name, arguments={"channel": "test", "text": text, **extra})))
            lines = [call(1, "Обновил"), call(2, "Вы проверили?"), call(3, "«тест»"),
                     call(4, "Да", profile="ru-formal"), call(5, "Да", channel="other"),
                     call(6, "Да", "unknown"), call(7, None), call(8, "Да", blocks=[]),
                     '{"id":9,"id":10}', "[]", call(11, "Проверьте")]
            proc = subprocess.run([sys.executable, "-I", str(SCRIPT), str(config),
                                   sys.executable, "-c", server, str(log)],
                                  input="\n".join(lines)+"\n", capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(log.read_text().splitlines(), [lines[0]])
            results = [json.loads(line) for line in proc.stdout.splitlines()]
            self.assertEqual(sum("error" in r for r in results), len(lines)-1)
            self.assertNotIn("проверили", proc.stdout)


class ComparisonTests(unittest.TestCase):
    def test_separate_first_final_and_blocked(self):
        from evals.compare_messages import compare

        def factory(provider, model):
            if model == "offline":
                raise ValueError()
            return lambda job, payload: {"body": "Вы?" if len(payload["conversation"]) == 1 else "Да"}

        rows = compare(["custom:offline", "claude:demo"], 1, factory)
        self.assertEqual(rows[0]["status"], "BLOCKED")
        self.assertEqual((rows[1]["first_pass"], rows[1]["final_pass"]), (2, 6))
