import unittest

from evals.angular.uncached import TraceError, audit


def traces():
    records = []
    for skill, task, before, after in [
        ("angular", "forms", 100, 60),
        ("angular", "signals", 80, 50),
    ]:
        for variant, tokens in [("before", before), ("after", after)]:
            for trial in range(1, 4):
                records.append(
                    {
                        "model": "local-qwen",
                        "revision": "public-revision",
                        "tools": ["read"],
                        "prompt_hash": "prompt-1",
                        "cache": "disabled",
                        "skill": skill,
                        "task_id": task,
                        "variant": variant,
                        "trial": trial,
                        "input_tokens": tokens + trial,
                        "latency_ms": 10 + trial,
                    }
                )
    return {
        "model": "local-qwen",
        "revision": "public-revision",
        "traces": records,
    }


class UncachedTraceAuditTest(unittest.TestCase):
    def test_reports_paired_median_and_p95(self):
        report = audit(traces())

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["tasks"], 2)
        self.assertEqual(report["skills"]["angular"]["traces"], 12)
        self.assertLess(report["skills"]["angular"]["after"]["input_tokens"]["median"],
                        report["skills"]["angular"]["before"]["input_tokens"]["median"])
        self.assertEqual(report["skills"]["angular"]["before"]["input_tokens"]["p95"], 103)
        self.assertGreater(report["skills"]["angular"]["paired_input_reduction"]["median"], 0)

    def test_rejects_enabled_cache(self):
        payload = traces()
        payload["traces"][0]["cache"] = "enabled"

        with self.assertRaisesRegex(TraceError, "cache must be explicitly disabled"):
            audit(payload)

    def test_rejects_unpaired_trials(self):
        payload = traces()
        payload["traces"].pop()

        with self.assertRaisesRegex(TraceError, "unpaired trials"):
            audit(payload)

    def test_rejects_less_than_three_trials(self):
        payload = traces()
        payload["traces"] = [
            trace for trace in payload["traces"] if trace["trial"] < 3
        ]

        with self.assertRaisesRegex(TraceError, "requires at least three"):
            audit(payload)


if __name__ == "__main__":
    unittest.main()
