import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkillPackTest(unittest.TestCase):
    def test_metadata_and_local_references(self):
        paths = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertTrue(paths)
        names = set()
        for path in paths:
            with self.subTest(path=path):
                content = path.read_text(encoding="utf-8")
                match = re.match(r"^---\nname: ([a-z0-9-]+)\ndescription: \"([^\n\"]+)\"\n---\n", content)
                self.assertIsNotNone(match)
                name, description = match.groups()
                self.assertEqual(name, path.parent.name)
                self.assertNotIn(name, names)
                names.add(name)
                self.assertLessEqual(len(name), 64)
                self.assertLessEqual(len(description), 1024)
                for target in re.findall(r"\]\((references/[^)]+)\)", content):
                    self.assertTrue((path.parent / target).is_file(), target)
        self.assertIn("engineering-review-orchestrator", names)
        self.assertIn("angular-typescript-refactoring", names)

    def test_skill_prose_has_no_em_dash(self):
        for path in (ROOT / "skills").rglob("*.md"):
            with self.subTest(path=path):
                self.assertNotIn("\u2014", path.read_text(encoding="utf-8"))

    def test_refactoring_route_and_contract(self):
        skill = ROOT / "skills/angular-typescript-refactoring"
        content = (skill / "SKILL.md").read_text(encoding="utf-8")
        routing = (ROOT / "skills/engineering-review-orchestrator/references/routing.md").read_text(encoding="utf-8")
        for marker in ("angular-typescript-refactoring", "в REVIEW только анализ", "в FIX разрешенные правки"):
            self.assertIn(marker, routing)
        for marker in ("В REVIEW режиме", "не запускай его повторно", "references/techniques.md", "references/verification.md"):
            self.assertIn(marker, content)

    def test_final_report_contract(self):
        report = (ROOT / 'skills/engineering-review-orchestrator/references/final-report.md').read_text(encoding='utf-8')
        for marker in ('### 🔴 Критично', '### 🟠 Стоит исправить', '### 🟡 Можно улучшить',
                       'Все четко, замечаний нет', 'Что сделать', 'Итоги проверки', 'Stage 2', 'pathHint'):
            self.assertIn(marker, report)

    def test_eval_cases_have_unique_ids_and_rubrics(self):
        cases = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        required = {"angular", "typescript", "csharp", "mixed", "taiga", "generic",
                    "missing", "duplicate", "cycle", "conflict", "readonly", "fix",
                    "blocked", "offline", "ambiguity", "overengineering", "di", "weak-test", "race",
                    "external-project-review", "external-global-review", "unavailable-inventory",
                    "unsafe-external-review", "report-verified", "report-clean", "report-fix",
                    "baseline-debt", "valid-abstraction", "reachable-guard", "equivalent-specialist",
                    "dom-disconnected", "template-expression", "literal-roundtrip", "async-boundary",
                    "stale-finally", "approval-guard",
                    "refactor-readonly", "refactor-direct", "refactor-preserve-api",
                    "refactor-di-lifetime", "refactor-reactivity", "refactor-css",
                    "refactor-atomic", "refactor-baseline", "refactor-fix-separation", "refactor-blocked"}
        self.assertTrue(required <= {case["id"] for case in cases})
        for case in cases:
            self.assertTrue(all(case.get(field) for field in ("prompt", "fixture", "expect")))


if __name__ == "__main__":
    unittest.main()
