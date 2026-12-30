"""Compare synthetic message drafts via trusted Claude Code compatible CLIs."""
import argparse
import importlib.util
import json
import subprocess

from evals.message_style import ROOT, SKILL, evaluate

SPEC = importlib.util.spec_from_file_location("providers", ROOT / "skills/review-memory/scripts/providers.py")
PROVIDERS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROVIDERS)


def compare(models, repeats, factory=PROVIDERS.ClaudeCode):
    instructions = "\n".join((SKILL / path).read_text(encoding="utf-8")
                             for path in ("SKILL.md", "references/style-quality-gate.md"))
    rows = []
    for spec in models:
        provider, _, model = spec.partition(":")
        try:
            cli = factory(provider, model)

            def complete(messages):
                return cli(instructions + '\nПроверку выполнит runner. Верни JSON {"body":"текст сообщения"}.',
                           {"conversation": messages[1:]})["body"]

            records = evaluate(complete, instructions, repeats)
            rows.append(dict(model=spec, total=len(records),
                             first_pass=sum(not row["attempts"][0]["issues"] for row in records),
                             final_pass=sum(row["status"] == "PASS" for row in records),
                             status="PASS" if all(row["status"] == "PASS" for row in records) else "FAIL",
                             semantic_status="NEEDS_ADJUDICATION", records=records))
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            rows.append(dict(model=spec, status="BLOCKED"))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+", help="claude:MODEL or custom:MODEL")
    parser.add_argument("--repeats", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    report = compare(args.models, args.repeats)
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(2 if any(r["status"] == "BLOCKED" for r in report)
                     else int(any(r["status"] == "FAIL" for r in report)))
