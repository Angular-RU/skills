import json
import unittest
from unittest import mock
from pathlib import Path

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
            self.assertEqual(
                partition.verify_mutation_kill()["mutations_killed"], 100
            )

    def test_manifest_has_no_unverified_history(self):
        data = partition.load()
        self.assertEqual(data["historical_replays"], [])
