"""Regression cases for the hosted scanner's structured quota failure."""
import copy
import json
import os
import runpy
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CHECK = Path(__file__).resolve().parents[1] / ".github/check_skills.py"
QUOTA = (
    "Daily usage limit reached for the public version of Agent-Scan. "
    "Unlock higher limits and enterprise features by contacting us at "
    "https://evo.ai.snyk.io/#contact-us."
)


class SkillSecurityQuotaTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.skills = self.root / "skills"
        folder = self.skills / "example"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: example\n---\n", encoding="utf-8")
        self.response = self.root / "response.json"
        self.summary = self.root / "summary.md"
        self.path = {
            "path": str(self.skills),
            "client": str(self.skills),
            "server_risks": [],
            "skill_risks": [],
            "error": {
                "message": QUOTA,
                "exception": "429, message='Too Many Requests'",
                "traceback": "Example traceback",
                "category": "analysis_error",
                "is_failure": True,
            },
        }

    def run_check(self, result, raw=None, fixture_digest=None):
        self.summary.unlink(missing_ok=True)
        self.response.write_text(json.dumps(result) if raw is None else raw, encoding="utf-8")
        command = [sys.executable, "-I", str(CHECK), "--response", str(self.response)]
        if fixture_digest is not None:
            # Inject an approval only in this isolated test process. The real
            # checker continues to use its owner-approved production digest.
            command = [sys.executable, "-I", "-c",
                       "import importlib.util, json, pathlib, sys; "
                       "spec = importlib.util.spec_from_file_location('checker', sys.argv[1]); "
                       "checker = importlib.util.module_from_spec(spec); "
                       "spec.loader.exec_module(checker); "
                       "checker.REVIEWED_LOW['review-memory']['digest'] = sys.argv[3]; "
                       "names = checker.inventory(pathlib.Path.cwd() / 'skills'); "
                       "checker.check_response(json.loads(pathlib.Path(sys.argv[2]).read_bytes()), names, True)",
                       str(CHECK), str(self.response), fixture_digest]
        return subprocess.run(
            command,
            cwd=self.root, env=dict(os.environ, HOME=str(self.root), GITHUB_STEP_SUMMARY=str(self.summary)),
            text=True, capture_output=True, timeout=10,
        )

    def envelope(self, path=None):
        return {"scan_path_responses": [self.path if path is None else path]}

    def clean_path(self):
        path = copy.deepcopy(self.path)
        del path["error"]
        path["skill_risks"] = [{"name": "example", "files": ["SKILL.md"], "risk_indexes": {}}]
        return path

    def test_exact_quota_is_blocked_warning_not_clean(self):
        process = self.run_check(self.envelope())
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("BLOCKED", process.stdout)
        self.assertIn("::warning", process.stdout)
        self.assertIn("BLOCKED", self.summary.read_text())
        self.assertNotIn("Checked 1 skills", process.stdout)
        self.assertNotIn("Example traceback", process.stdout)

    def test_scanner_home_relative_path_is_supported(self):
        path = copy.deepcopy(self.path)
        path["path"] = "~/skills"
        self.assertEqual(self.run_check(self.envelope(path)).returncode, 0)
        self.assertIn("BLOCKED", self.summary.read_text())

    def test_clean_result_passes_without_quota_warning(self):
        process = self.run_check(self.envelope(self.clean_path()))
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("Checked 1 skills (cloud scan)", process.stdout)
        self.assertNotIn("::warning", process.stdout)
        self.assertFalse(self.summary.exists())

    def test_unknown_errors_and_partial_results_are_not_downgraded(self):
        changes = [
            {"message": "Unauthorized"},
            {"exception": "401, message='Unauthorized'"},
            {"exception": None},
            {"server_output": "Unexpected output"},
            {"message": QUOTA + " A second error occurred."},
            {"category": "skill_scan_error"},
            {"is_failure": False},
            {"is_failure": 1},
        ]
        for change in changes:
            with self.subTest(change=change):
                path = copy.deepcopy(self.path)
                path["error"].update(change)
                process = self.run_check(self.envelope(path))
                self.assertNotEqual(process.returncode, 0)
                self.assertFalse(self.summary.exists())

        for key, value in [
            ("skill_risks", [{"name": "example", "risk_indexes": {"injection": {}}}]),
            ("server_risks", [{"name": "unexpected"}]),
            ("server_risks", None),
            ("path", "/unrelated/skills"),
            ("extra", {"risk": True}),
        ]:
            with self.subTest(key=key, value=value):
                path = copy.deepcopy(self.path)
                path[key] = value
                process = self.run_check(self.envelope(path))
                self.assertNotEqual(process.returncode, 0)
                self.assertFalse(self.summary.exists())

    def test_malformed_missing_mixed_or_multiple_results_fail(self):
        missing = copy.deepcopy(self.path)
        del missing["skill_risks"]
        for result in [
            {},
            self.envelope(missing),
            {"scan_path_responses": []},
            {"scan_path_responses": [self.path, self.clean_path()]},
            {"scan_path_responses": [self.path], "other": "unexpected"},
        ]:
            with self.subTest(result=result):
                process = self.run_check(result)
                self.assertNotEqual(process.returncode, 0)
                self.assertFalse(self.summary.exists())
        self.assertNotEqual(self.run_check(None, raw="{broken").returncode, 0)

    def test_real_risk_and_incomplete_coverage_fail(self):
        risky = self.clean_path()
        risky["skill_risks"][0]["risk_indexes"] = {"prompt_injection": {"score": 900}}
        process = self.run_check(self.envelope(risky))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Snyk reported security risks", process.stderr)
        incomplete = self.clean_path()
        incomplete["skill_risks"].clear()
        process = self.run_check(self.envelope(incomplete))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Incomplete skill coverage", process.stderr)

    def test_risk_coordinates_are_safe_and_still_block(self):
        path = self.clean_path()
        path["skill_risks"][0]["risk_indexes"] = {"third_party_content_exposure": {
            "score": 600, "evidence": "PRIVATE PAYLOAD",
            "locations": [{"start": {"path": "SKILL.md", "line": 3}},
                          {"start": {"path": "../../PRIVATE PATH", "line": 1}},
                          {"start": {"path": "SKILL.md", "line": "::error::PRIVATE LINE"}}],
        }}
        result = self.run_check(self.envelope(path))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SKILL.md:3", result.stdout)
        self.assertIn("score: 600", result.stdout)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)

    def reviewed_path(self):
        path = self.clean_path()
        locations = [
            {"start": {"path": "configure.md", "line": 1}},
            {"start": {"path": "scripts/learn.py", "line": 530}},
            {"start": {"path": "scripts/policy.py", "line": 69}},
            {"start": {"path": "maintenance.md", "line": 5}},
            {"start": {"path": "scripts/weekly.py", "line": 86}},
        ]
        detail = {"score": 100, "evidence": "Local application state", "locations": locations}
        path["skill_risks"].append({
            "name": "review-memory", "files": ["SKILL.md"],
            "risk_indexes": {"modifying_system_services": detail},
        })
        return path

    def test_only_exact_reviewed_low_is_allowed(self):
        folder = self.skills / "review-memory"
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(b"---\nname: review-memory\n---\n")
        # Fixed SHA-256 for the synthetic bundle, not the current checkout.
        fixture_digest = "549b84e33967697adc1e0413dee2bb0905a73c59a1773e927e29ced4f2404a2e"
        path = self.reviewed_path()
        detail = path["skill_risks"][1]["risk_indexes"]["modifying_system_services"]

        def check(value):
            return self.run_check(self.envelope(value), fixture_digest=fixture_digest)

        result = check(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reviewed LOW exception", result.stdout)
        self.assertIn("Not a risk-free verdict", self.summary.read_text())
        for change in (
            lambda v: v.update(score=300),
            lambda v: v["locations"][0]["start"].update(line=37),
            lambda v: v["locations"].pop(),
            lambda v: v.update(unexpected=True),
        ):
            changed = copy.deepcopy(path)
            change(changed["skill_risks"][1]["risk_indexes"]["modifying_system_services"])
            self.assertNotEqual(check(changed).returncode, 0)
        changed = copy.deepcopy(path)
        changed["skill_risks"][1]["risk_indexes"]["secret_detection"] = {"score": 100}
        self.assertNotEqual(check(changed).returncode, 0)
        changed = copy.deepcopy(path)
        changed["skill_risks"][0]["risk_indexes"] = {"modifying_system_services": detail}
        self.assertNotEqual(check(changed).returncode, 0)
        (folder / "SKILL.md").write_text("---\nname: review-memory\n---\nChanged source\n", encoding="utf-8")
        self.assertNotEqual(check(path).returncode, 0)

    def test_checkout_low_requires_actual_owner_approved_digest(self):
        folder = self.skills / "review-memory"
        shutil.copytree(CHECK.parents[1] / "skills/review-memory", folder,
                        ignore=shutil.ignore_patterns("__pycache__"))
        checker = runpy.run_path(str(CHECK))
        approved = checker["skill_digest"](folder) == checker["REVIEWED_LOW"]["review-memory"]["digest"]
        result = self.run_check(self.envelope(self.reviewed_path()))
        if approved:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("reviewed LOW exception", result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Snyk reported security risks", result.stderr)
            self.assertFalse(self.summary.exists())

    def test_mcp_low_is_bound_to_bundle_locations_and_score(self):
        folder = self.skills / "leave-message"
        shutil.copytree(CHECK.parents[1] / "skills/leave-message", folder,
                        ignore=shutil.ignore_patterns("__pycache__"))
        checker = runpy.run_path(str(CHECK))
        # Independently pin the bytes from the reviewed run (53145863913).
        # Deriving the expected result from the checker alone hid a wrong digest.
        reviewed = "d8effa30f58a23e865cdeff0b3475679a3b5dfb2bf454026fc75de5ecec81e86"
        self.assertEqual(checker["REVIEWED_LOW"]["leave-message"]["digest"], reviewed)
        approved = checker["skill_digest"](folder) == reviewed
        path = self.clean_path()
        detail = {"score": 100, "evidence": "MCP stdio", "locations": [
            {"start": {"path": "references/style-quality-gate.md", "line": 36}},
            {"start": {"path": "scripts/mcp_gate.py", "line": 63}},
        ]}
        risks = {"modifying_system_services": detail}
        path["skill_risks"].append({"name": "leave-message", "files": ["SKILL.md"], "risk_indexes": risks})

        def check():
            return self.run_check(self.envelope(path))

        result = check()
        self.assertEqual(result.returncode == 0, approved, result.stderr)
        if approved:
            self.assertIn("leave-message modifying_system_services", self.summary.read_text())
        detail["score"] = 101
        self.assertNotEqual(check().returncode, 0)
        detail["score"] = 100
        detail["locations"][1]["start"]["line"] = 64
        self.assertNotEqual(check().returncode, 0)
        detail["locations"][1]["start"]["line"] = 63
        risks["secret_detection"] = dict(detail, score=600)
        self.assertNotEqual(check().returncode, 0)
        del risks["secret_detection"]
        (folder / "scripts/mcp_gate.py").write_text("# changed")
        self.assertNotEqual(check().returncode, 0)

    def test_inventory_remains_blocking_even_with_quota(self):
        (self.skills / "unexpected.txt").write_text("bad inventory", encoding="utf-8")
        process = self.run_check(self.envelope())
        self.assertNotEqual(process.returncode, 0)
        self.assertFalse(self.summary.exists())
