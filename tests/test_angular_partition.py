import json
import unittest
from unittest import mock

from evals.angular import partition


class AngularPartitionTest(unittest.TestCase):
    def test_manifest_is_frozen_and_disjoint(self):
        data = partition.load()
        self.assertEqual(data["source"]["repository"], "Angular-RU/skills")
        self.assertEqual(len(data["train"]), 80)
        self.assertEqual(len(data["held_out"]), 20)
        self.assertEqual(set(data["train"]).isdisjoint(data["held_out"]), True)

    def test_mutation_report_requires_the_real_verifier(self):
        with mock.patch.object(
            partition.subprocess,
            "check_output",
            return_value=json.dumps(
                [{"id": item}
                 for item in partition.load()["train"] + partition.load()["held_out"]]
            ),
        ):
            result = partition.verify_mutation_kill()
            self.assertEqual(result["mutations_killed"], 107)
            self.assertEqual(result["historical_replays"], 7)

    def test_manifest_has_pinned_history(self):
        data = partition.load()
        self.assertEqual(data["historical_replays"], [
            "angular-form-control-set-value-untracked",
            "angular-form-group-prototype-shadowed-controls",
            "angular-incremental-hydration-routed-views",
            "angular-form-control-reset-event",
            "taiga-accordion-aria-controls",
            "nx-release-conventional-scope",
            "dotnet-runtime-enum-equals-evaluation-order",
        ])
        self.assertEqual(partition.historical.verify()["mutations_killed"], 7)
