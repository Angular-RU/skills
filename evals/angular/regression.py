"""Compare the merged Angular skill against both the PR base and no skill."""
import argparse
import json
from pathlib import Path
import subprocess

from . import local_model, repair, sandbox
from .compare import plan, evaluate

SKILL = Path("skills/angular-feature-development/SKILL.md")
SHARDS = 10


def measure(task, skill, complete, image):
    correct = 0
    for _, messages, expected in plan([task], {"angular-ru": skill}, 3, balanced=True):
        result = evaluate(messages, expected, lambda m: complete(m, 32))
        if result["status"] == "BLOCKED":
            raise RuntimeError("Missing selection evidence")
        correct += result["status"] == "PASS"
    fix = repair.solve(task, complete, image, skill)
    if fix["status"] not in {"PASS", "FAIL", "RUNTIME_ERROR", "TYPE_ERROR", "INVALID"}:
        raise RuntimeError("Incomplete or resource-limited repair")
    return {"selection": correct,
            "compiled": int(fix["status"] in {"PASS", "FAIL", "RUNTIME_ERROR"}),
            "passed": int(fix["status"] == "PASS")}


def check(tasks, before, after, complete, image):
    failures = []
    if not before.strip() or not after.strip() or before == after or not tasks:
        raise ValueError("Expected two distinct skills and at least one task")
    for task in tasks:
        base = measure(task, before, complete, image)
        candidate = measure(task, after, complete, image)
        baseline = measure(task, "", complete, image)
        print(task["id"], {"base": base, "candidate": candidate, "no-skill": baseline}, flush=True)
        for label, reference in (("base", base), ("no-skill", baseline)):
            for metric in ("selection", "compiled", "passed"):
                if candidate[metric] < reference[metric]:
                    failures.append(f"{task['id']} {metric} vs {label}")
    if failures:
        raise ValueError("Benchmark regression: " + ", ".join(failures))


def suite():
    rows = json.loads(subprocess.check_output(["node", "verify.ts", "--json"], cwd=sandbox.HERE))
    fixtures = sandbox.fixtures()
    by_id = {t["id"]: t for t in fixtures}
    # verify.ts enforces the suite size. Each shard must receive at least one task.
    if (len(rows) < SHARDS or len(rows) != len(fixtures) or len(by_id) != len(rows)
            or set(by_id) != {t["id"] for t in rows}):
        raise ValueError("Invalid public suite")
    return [dict(by_id[r["id"]], **r) for r in rows]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("shard", type=int, choices=range(SHARDS))
    args = parser.parse_args()
    tasks = suite()[args.shard::SHARDS]
    check(tasks, SKILL.read_text(), args.candidate.read_text(), local_model.load(), sandbox.image_id())
