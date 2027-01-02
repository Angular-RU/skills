from pathlib import Path
import subprocess
from textwrap import dedent
from unittest import TestCase
from unittest.mock import patch

from evals.angular import regression


class SkillsGateTest(TestCase):
    def test_gate_script(self):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/validate.yml"
        script = dedent(workflow.read_text().split("\n  gate:\n")[1].split("run: |\n")[1])
        defaults = dict(VALIDATE="success", SCOPE="success", SECURITY="success", BENCHMARK="success", BASELINE="success",
                        REQUIRED="false", PAIRED="skipped", CHANGED="false", CLOUD="")
        def accepts(**changes):
            return subprocess.run(["bash", "-e", "-c", script], env=defaults | changes,
                                  capture_output=True, timeout=5).returncode == 0
        self.assertTrue(accepts())
        self.assertTrue(accepts(CHANGED="true", CLOUD="verified"))
        self.assertFalse(accepts(CHANGED="true"))
        self.assertFalse(accepts(CHANGED=""))
        for check in ("VALIDATE", "SCOPE", "SECURITY", "BENCHMARK", "BASELINE"):
            for state in ("failure", "cancelled", "skipped", ""):
                self.assertFalse(accepts(**{check: state}))
        for result in ("failure", "cancelled", "skipped", "success"):
            self.assertEqual(accepts(CHANGED="true", CLOUD="verified", REQUIRED="true",
                                     PAIRED=result), result == "success")

    def test_suite_matches_exporter_without_fixed_count(self):
        import json
        for size in (30, 40):
            tasks = [dict(id=str(i)) for i in range(size)]
            with (patch.object(regression.subprocess, "check_output", return_value=json.dumps(tasks)),
                  patch.object(regression.sandbox, "fixtures", return_value=tasks)):
                self.assertEqual(len(regression.suite()), size)
                tasks[-1] = tasks[0]
                with self.assertRaises(ValueError):
                    regression.suite()
