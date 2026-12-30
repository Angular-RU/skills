import copy
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/execution-harness/scripts/harness.py"
spec = importlib.util.spec_from_file_location("execution_harness", SCRIPT)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

TRX = """<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">
<ResultSummary><Counters total="2" executed="2" passed="2" failed="0"/>
</ResultSummary></TestRun>"""


def check(kind="exit", code="pass", name="example", timeout=10):
    return {"id": name, "kind": kind, "argv": [sys.executable, "-c", code], "timeout": timeout}


class HarnessTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.root = self.directory / "project"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture",
                        "--allow-empty"], check=True)

    def test_exit_and_history(self):
        checks = [check(code="print('synthetic-private-marker')")]
        report = h.execute(self.root, checks)
        self.assertTrue(h.quality_gate(report, checks))
        history = self.directory / "history.sqlite"
        h.save_history(history, report, True)
        with sqlite3.connect(history) as db:
            saved, passed = db.execute("SELECT report, passed FROM runs").fetchone()
        self.assertEqual(passed, 1)
        self.assertEqual(json.loads(saved), report)
        self.assertNotIn("synthetic-private-marker", saved)

    def test_failed_checks_continue(self):
        checks = [check(code="raise SystemExit(4)", name="first"), check(name="second")]
        report = h.execute(self.root, checks)
        self.assertEqual([x["status"] for x in report["checks"]], ["FAIL", "PASS"])
        self.assertFalse(h.quality_gate(report, checks))

    def test_missing_executable_and_timeout(self):
        missing = check()
        missing["argv"] = [str(self.directory / "nonexistent")]
        self.assertEqual(h.run_check(missing, self.root)["reason"], "unavailable")
        row = h.run_check(check(code="import time; time.sleep(20)", timeout=1), self.root)
        self.assertEqual((row["status"], row["reason"]), ("BLOCKED", "timeout"))

    def test_unittest_real_execution(self):
        (self.root / "sample.py").write_text(
            "import unittest\nclass Sample(unittest.TestCase):\n def test_value(self): self.assertEqual(4, 2+2)\n"
        )
        c = check("unittest")
        c["argv"] = [sys.executable, "-m", "unittest", "sample"]
        report = h.execute(self.root, [c])
        self.assertEqual(report["checks"][0]["tests"]["passed"], 1)
        self.assertTrue(h.quality_gate(report, [c]))

    def test_unittest_zero_missing_and_skips(self):
        for output in ("", "Ran 0 tests in 0.000s\n\nOK", "Ran 2 tests in 0.001s\n\nOK (skipped=1)"):
            with self.subTest(output=output):
                c = check("unittest", f"print({output!r})")
                self.assertEqual(h.run_check(c, self.root)["status"], "FAIL")

    def test_trx_fresh_result(self):
        c = check("trx")
        c["argv"] += ["{results}"]
        c["argv"][2] = (
            "from pathlib import Path; import sys; "
            f"(Path(sys.argv[1])/'sample.trx').write_text({TRX!r})"
        )
        result = h.execute(self.root, [c])
        self.assertTrue(h.quality_gate(result, [c]))
        self.assertEqual(result["checks"][0]["tests"]["total"], 2)
        c["argv"][2] = "pass"
        self.assertEqual(h.run_check(c, self.root)["status"], "FAIL")

    def test_trx_rejects_doctype_across_encodings(self):
        path = self.directory / "result.trx"
        for encoding in ("utf-8", "utf-16"):
            with self.subTest(encoding=encoding):
                path.write_bytes(("<!DOCTYPE TestRun>" + TRX).encode(encoding))
                self.assertIsNone(h.trx_counts(self.directory))
                path.write_bytes(TRX.encode(encoding))
                self.assertEqual(h.trx_counts(self.directory)["passed"], 2)

    def test_trx_non_successful_run_outcome_blocks_gate(self):
        for outcome, expected in (("Completed", True), ("Failed", False),
                                  ("Aborted", False), ("Timeout", False)):
            with self.subTest(outcome=outcome):
                xml = TRX.replace("<ResultSummary>", f'<ResultSummary outcome="{outcome}">')
                c = check("trx")
                c["argv"] += ["{results}"]
                c["argv"][2] = (
                    "from pathlib import Path; import sys; "
                    f"(Path(sys.argv[1])/'sample.trx').write_text({xml!r})"
                )
                report = h.execute(self.root, [c])
                self.assertEqual(h.quality_gate(report, [c]), expected)

    def test_trx_invalid_or_zero(self):
        for xml in ("<bad>", TRX.replace('total="2"', 'total="0"'), TRX.replace(
            'executed="2" passed="2"', 'executed="1" passed="1"'
        )):
            with self.subTest(xml=xml):
                c = check("trx")
                c["argv"] += ["{results}"]
                c["argv"][2] = (
                    "from pathlib import Path; import sys; "
                    f"(Path(sys.argv[1])/'sample.trx').write_text({xml!r})"
                )
                self.assertEqual(h.run_check(c, self.root)["status"], "FAIL")

    def test_gate_rejects_missing_or_tampered_evidence(self):
        c = check("unittest", "print('Ran 2 tests in 0.001s\\n\\nOK')")
        checks = [c]
        report = h.execute(self.root, checks)
        self.assertTrue(h.quality_gate(report, checks))
        for mutate in (
            lambda r: r["checks"].clear(),
            lambda r: r["checks"][0].update(outputSha256=None),
            lambda r: r["checks"][0].update(exitCode=1),
            lambda r: r["checks"][0]["tests"].update(passed=1),
            lambda r: r.update(planSha256="0" * 64),
            lambda r: r["checks"][0].update(status="BLOCKED"),
        ):
            clone = copy.deepcopy(report)
            mutate(clone)
            self.assertFalse(h.quality_gate(clone, checks))

    def test_invalid_plan(self):
        for plan in ({"checks": []}, {"checks": [check(), check()]},
                     {"checks": [check(timeout=0)]}, {"checks": [check("trx")]}):
            with self.assertRaises(ValueError):
                h.plan_checks(plan)

    def test_checkout_change_blocks(self):
        c = check(code="from pathlib import Path; Path('unexpected').touch()")
        report = h.execute(self.root, [c])
        self.assertEqual(report["checks"][0]["reason"], "checkout-changed")
        self.assertFalse(h.quality_gate(report, [c]))

    def test_new_path_blocks_already_dirty_checkout(self):
        (self.root / "existing").mkdir()
        (self.root / "existing/first").touch()
        checks = [check(code="from pathlib import Path; Path('existing/unexpected').touch()")]
        report = h.execute(self.root, checks)
        self.assertTrue(report["dirty"])
        self.assertEqual(report["checks"][0]["reason"], "checkout-changed")
        self.assertFalse(h.quality_gate(report, checks))

    def test_new_path_blocks_already_dirty_profile(self):
        (self.root / "existing").touch()
        checks = [check(code="from pathlib import Path; Path('unexpected').touch()")]

        def prepare(root, plan, ready, run):
            return checks, [run(checks[0], root)], []

        report, actual = h.profile_report(self.root, {}, [], prepare)
        self.assertTrue(report["dirty"])
        self.assertEqual(report["checks"][0]["reason"], "checkout-changed")
        self.assertFalse(h.quality_gate(report, actual))

    def test_unchanged_dirty_checkout_still_passes(self):
        (self.root / "existing").touch()
        checks = [check()]
        report = h.execute(self.root, checks)
        self.assertTrue(report["dirty"])
        self.assertTrue(h.quality_gate(report, checks))

    def test_output_limit(self):
        row = h.run_check(check(code="print('x' * 4194305)"), self.root)
        self.assertEqual(row["reason"], "evidence-limit")
        self.assertEqual(row["status"], "FAIL")

    def test_cli_explicit_approval_fresh_report_and_opt_in_history(self):
        plan = self.directory / "plan.json"
        plan.write_text(json.dumps({"checks": [check()]}))
        report = self.directory / "report.json"
        cmd = [sys.executable, "-I", str(SCRIPT), "--root", str(self.root),
               "--plan", str(plan), "--report", str(report)]
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
        self.assertFalse(report.exists())
        self.assertEqual(subprocess.run(cmd + ["--approved"], capture_output=True).returncode, 0)
        self.assertTrue(report.exists())
        self.assertEqual(subprocess.run(cmd + ["--approved"], capture_output=True).returncode, 2)
        self.assertFalse((self.directory / "history.sqlite").exists())

    def test_summary_requires_counts_and_successful_exit(self):
        counts = dict(total=1, passed=1, failed=0, skipped=0)
        c = check("summary")
        row = h.run_check(c, self.root, parse_counts=lambda data: counts)
        self.assertEqual(row["status"], "PASS")
        missing = h.run_check(c, self.root)
        self.assertEqual(missing["status"], "BLOCKED")
        failed = h.run_check(check("summary", "raise SystemExit(2)"), self.root,
                             parse_counts=lambda data: counts)
        self.assertEqual(failed["status"], "FAIL")
        gates = h.group_gates([dict(c, group="unit"), dict(c, group="api")], [row, missing])
        self.assertEqual(gates, dict(unit="PASS", api="INCOMPLETE",
                                     executedRegression="PASS", coverage="INCOMPLETE"))

    def test_incomplete_is_distinct_from_failed(self):
        rows = [{"status": "BLOCKED"}, {"status": "PASS"}]
        self.assertEqual(h.summarize(rows)["verdict"], "INCOMPLETE")
        self.assertEqual(h.summarize(rows + [{"status": "FAIL"}])["verdict"], "FAIL")

    def test_preflight_block_does_not_execute(self):
        row = h.run_check(check(code="raise SystemExit(4)"), self.root, "not-ready")
        self.assertIsNone(row["exitCode"])
        self.assertEqual(row["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
