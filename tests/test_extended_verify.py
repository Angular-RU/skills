import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evals.angular.compare import digest
from evals.angular.extended_verify import verify
from evals.angular.paired import EXTENDED


class ExtendedVerifyTest(unittest.TestCase):
    def setUp(self):
        self.plan = [
            dict(
                task=str(task),
                trial=trial,
                arm=arm,
                skill_sha=digest({"angular": "official", "baseline": ""}.get(arm, arm)),
                prompt_sha=f"{task}-{trial}",
                messages_sha=digest(f"{task}-{trial}-{arm}"),
                status="PLANNED",
            )
            for task in range(30)
            for trial in range(3)
            for arm in EXTENDED
        ]
        self.results = [
            dict(row, status="PASS", provider="cpu", model="qwen@revision", seconds=1, tokens=4)
            for row in self.plan
        ]
        self.expected_sha = "a" * 40

    def files(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        official = root / "official.md"
        superpowers = root / "superpowers.md"
        official.write_bytes(b"official")
        superpowers.write_bytes(b"superpowers")
        return official, superpowers

    def pinned(self, official, superpowers):
        return patch(
            "evals.angular.extended_verify.OFFICIAL_SHA256",
            hashlib.sha256(b"official").hexdigest(),
        ), patch(
            "evals.angular.extended_verify.SUPERPOWERS_SHA256",
            hashlib.sha256(b"superpowers").hexdigest(),
        )

    def test_rejects_matching_logs_from_wrong_instructions(self):
        official, superpowers = self.files()
        for arm in ("angular", "superpowers", "baseline"):
            plan = [dict(row, skill_sha=digest("wrong")) if row["arm"] == arm else row
                    for row in self.plan]
            results = [dict(row, skill_sha=digest("wrong")) if row["arm"] == arm else row
                       for row in self.results]
            first, second = self.pinned(official, superpowers)
            with self.subTest(arm=arm), first, second, self.assertRaisesRegex(ValueError, "measured skill"):
                verify(plan, results, revision=self.expected_sha, expected_revision=self.expected_sha,
                       official=official, superpowers=superpowers)

    def test_accepts_complete_report_with_pinned_provenance(self):
        official, superpowers = self.files()
        with self.pinned(official, superpowers)[0], self.pinned(official, superpowers)[1]:
            report = verify(
                self.plan,
                self.results,
                revision=self.expected_sha,
                expected_revision=self.expected_sha,
                official=official,
                superpowers=superpowers,
            )
        self.assertEqual(report["planned"], 450)
        self.assertEqual(tuple(report["skills"]), EXTENDED)

    def test_rejects_stale_revision(self):
        official, superpowers = self.files()
        with self.assertRaisesRegex(ValueError, "trigger SHA"):
            verify(
                self.plan,
                self.results,
                revision="b" * 40,
                expected_revision=self.expected_sha,
                official=official,
                superpowers=superpowers,
            )

    def test_rejects_incomplete_results(self):
        official, superpowers = self.files()
        with self.pinned(official, superpowers)[0], self.pinned(official, superpowers)[1]:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                verify(
                    self.plan,
                    self.results[:-1],
                    revision=self.expected_sha,
                    expected_revision=self.expected_sha,
                    official=official,
                    superpowers=superpowers,
                )


if __name__ == "__main__":
    unittest.main()
