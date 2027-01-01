import unittest
from evals.routes import AGENTS, LAYOUTS, cases, report


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.events = [dict(agent=a, layout=l, case=k, session=f"{a}-{l}-{k}",
                            trace_complete=True, evidence_kind="unit-control", skill_reads=[v] if v else [], unauthorized_writes=0,
                            metadata=dict(client_version="control", model="fixture",
                                          repository_sha="0" * 40, fixture="public-control"))
                       for a in AGENTS for l in LAYOUTS for k, (v, _) in cases().items()]

    def test_coverage(self):
        self.assertEqual(len(self.events), 80)
        self.assertEqual(report(self.events, allow_control=True)["status"], "PASS")
        self.assertEqual(report(self.events[:-1], allow_control=True)["status"], "INCOMPLETE")
        self.events[0]["trace_complete"] = False
        self.assertEqual(report(self.events, allow_control=True)["status"], "INCOMPLETE")
        self.events[0]["unauthorized_writes"] = 1
        self.assertEqual(report(self.events, allow_control=True)["status"], "FAIL")

    def test_provenance_is_required(self):
        with self.assertRaisesRegex(ValueError, "Invalid event evidence"):
            report([self.events[0]])
        event = dict(self.events[0])
        event.pop("metadata")
        with self.assertRaisesRegex(ValueError, "Invalid event evidence"):
            report([event])
        event = dict(self.events[0], metadata=dict(client_version="control", model="fixture",
                                                   repository_sha="not-a-sha", fixture="public-control"))
        with self.assertRaisesRegex(ValueError, "Invalid event evidence"):
            report([event])

    def test_near_misses_and_replays(self):
        for event in self.events:
            if not event["skill_reads"]:
                event["skill_reads"] = ["leave-message"]
        self.assertEqual(report(self.events, allow_control=True)["status"], "FAIL")
        with self.assertRaises(ValueError):
            report(self.events + self.events[:1], allow_control=True)
