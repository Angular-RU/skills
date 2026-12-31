from unittest import TestCase
from unittest.mock import patch
from evals.angular import full


class FullTest(TestCase):
    def test_matrix(self):
        tasks = [dict(id=str(n), request="fixture", candidates=["a","b","c"]) for n in range(30)]
        skills = {"angular":"official", "angular-ru":"local", "baseline":""}
        def stub(task, *args):
            return dict(task=task["id"], image="image", status="FAIL", attempts=[dict(status="FAIL")])
        with patch.object(full.repair, "solve", stub), patch("builtins.print"):
            parts = [dict(full.run(tasks[i::15], skills, lambda *_: ('{"choice":"A"}', {"total_tokens":1}), "image"),
                          commit="revision", revision=full.local_model.REVISION) for i in range(15)]
        result = full.collect(tasks, skills, parts, "revision")
        self.assertEqual(result["summary"]["completed"], 270)
        self.assertEqual(len(result["repairs"]), 30)
        for bad in (parts[:-1], parts + parts[:1], [dict(parts[0], commit="other"), *parts[1:]]):
            with self.assertRaises(ValueError):
                full.collect(tasks, skills, bad, "revision")
        parts[0]["selection"].pop()
        with self.assertRaises(ValueError):
            full.collect(tasks, skills, parts, "revision")
