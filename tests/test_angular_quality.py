import json
from pathlib import Path
from unittest import TestCase

from evals.angular.quality import assess
from evals.angular.adjudication import validate


class QualityTest(TestCase):
    def test_strict_adjudication_requires_traceable_independent_records(self):
        task_ids = ["a", "b"]
        records = [
            dict(task="a", reviewer="reviewer-1", evidence=["trace/a.json#1"],
                 independent=True, evidence_kind="generated-repair", decision="tp",
                 critical_tp=1, critical_fn=0, fabricated_apis=0,
                 unauthorized_writes=0, style_violations=0),
            dict(task="b", reviewer="reviewer-1", evidence=["trace/b.json#1"],
                 independent=True, evidence_kind="generated-repair", decision="fp",
                 critical_tp=0, critical_fn=1, fabricated_apis=0,
                 unauthorized_writes=0, style_violations=0),
        ]
        review = validate(records, task_ids)
        self.assertEqual(review["a"]["tp"], 1)
        self.assertEqual(review["b"]["fp"], 1)
        self.assertEqual(set(review), set(task_ids))
        self.assertEqual(set(review["a"]), {"tp", "fp", "critical_tp", "critical_fn",
                                             "fabricated_apis", "unauthorized_writes",
                                             "style_violations"})

    def test_strict_adjudication_rejects_controls_missing_evidence_or_coverage(self):
        base = dict(task="a", reviewer="reviewer-1", evidence=["trace/a.json#1"],
                    independent=True, evidence_kind="generated-repair", decision="tp",
                    critical_tp=0, critical_fn=0, fabricated_apis=0,
                    unauthorized_writes=0, style_violations=0)
        for change in ({"evidence_kind": "unit-control"}, {"evidence": []},
                       {"independent": False}, {"decision": "unknown"}):
            with self.assertRaises(ValueError):
                validate([dict(base, **change)], ["a"])
        with self.assertRaises(ValueError):
            validate([base], ["a", "b"])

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
