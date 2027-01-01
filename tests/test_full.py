from unittest import TestCase
from unittest.mock import patch
from evals.angular import full, quality
from pathlib import Path
from runpy import run_path


class FullTest(TestCase):
    def test_matrix(self):
        for size in (30, 40, 50, 100):
            with self.subTest(size=size):
                self.matrix(size)

    def matrix(self, size):
        tasks = [dict(id=str(n), request="fixture", candidates=["a","b","c"]) for n in range(size)]
        skills = {"angular":"official", "angular-ru":"local", "baseline":""}
        def stub(task, *args):
            return dict(task=task["id"], image="image", status="FAIL", attempts=[dict(status="FAIL", tokens=2, seconds=1, edit="body")])
        with patch.object(full.repair, "solve", stub), patch("builtins.print"):
            parts = [dict(full.run(tasks[i::15], skills, lambda *_: ('{"choice":"A"}', {"total_tokens":1}), "image"),
                          commit="revision", revision=full.local_model.REVISION) for i in range(15)]
        result = full.collect(tasks, skills, parts, "revision")
        self.assertEqual(result["summary"]["completed"], size * 9)
        self.assertEqual(len(result["repairs"]), size)
        project = run_path(str(Path(__file__).resolve().parents[1] / "dashboard" / "prepare.py"))["project"]
        snapshot = project(dict(result, commit="a" * 40), 123)
        self.assertEqual(len(snapshot["tasks"]), size)
        self.assertEqual(quality.assess(snapshot["tasks"])["failed"], ["task_success"])
        with self.assertRaises(ValueError):
            quality.assess(snapshot["tasks"][:-1])
        with self.assertRaises(ValueError):
            full.collect(tasks, skills, [dict(result, repairs=result["repairs"][:size-1])], "revision")
        for bad in (parts[:-1], parts + parts[:1], [dict(parts[0], commit="other"), *parts[1:]]):
            with self.assertRaises(ValueError):
                full.collect(tasks, skills, bad, "revision")
        parts[0]["selection"].pop()
        with self.assertRaises(ValueError):
            full.collect(tasks, skills, parts, "revision")
