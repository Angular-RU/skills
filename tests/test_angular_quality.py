import json
from pathlib import Path
from unittest import TestCase

from evals.angular.quality import assess


class QualityTest(TestCase):
    def test_published_cpu_run(self):
        runs = json.loads((Path(__file__).resolve().parents[1] / "dashboard/results.json").read_text())
        result = assess(next(r["tasks"] for r in runs if r["run"] == 53019617914))
        self.assertEqual((result["compiled"], result["passed"]), (3, 2))
        self.assertEqual(result["failed"], ["compile", "task_success"])

    def test_malformed_attempts_are_rejected_as_incomplete_input(self):
        tasks = [dict(task=str(i), attempts=[dict(status="PASS")]) for i in range(30)]
        for malformed in (
            [dict(task=str(i), attempts=[{}]) for i in range(30)],
            [dict(task=str(i), attempts=None) for i in range(30)],
            [dict(task=str(i), attempts=[dict(status="PASS"), dict(status="FAIL")]) for i in range(30)],
        ):
            with self.assertRaises(ValueError):
                assess(malformed)
        malformed = list(tasks)
        malformed[0] = dict(attempts=tasks[0]["attempts"])
        with self.assertRaises(ValueError):
            assess(malformed)

    def test_thresholds_and_coverage(self):
        tasks = [dict(task=str(i), attempts=[dict(status="PASS" if i < 27 else "FAIL")]) for i in range(30)]
        review = {t["task"]: dict(tp=19, fp=1, critical_tp=9, critical_fn=1,
                                  fabricated_apis=0, unauthorized_writes=0, style_violations=0) for t in tasks}
        self.assertEqual(assess(tasks)["status"], "INCOMPLETE")
        self.assertEqual(assess(tasks, review)["status"], "PASS")
        review["0"].update(fp=2, critical_fn=2, unauthorized_writes=1)
        self.assertEqual(set(assess(tasks, review)["failed"]), {"precision", "critical_recall", "unauthorized_writes"})
        tasks[0]["attempts"][0]["status"] = "BLOCKED"
        with self.assertRaises(ValueError):
            assess(tasks, review)
