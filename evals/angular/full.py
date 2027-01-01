"""Full CPU comparison. One fresh Docker project per generated edit."""
import argparse
import json
from pathlib import Path
import subprocess
import time

from . import local_model, paired, repair, sandbox
from .compare import OFFICIAL, ROOT, digest, evaluate, plan

SHARDS = 15


def inputs(path):
    official = path.read_text(encoding="utf-8")
    if digest(official) != OFFICIAL:
        raise ValueError("Official skill digest mismatch")
    skills = {"baseline": "", "angular": official,
              "angular-ru": (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8")}
    choices = json.loads(subprocess.check_output(["node", "verify.ts", "--json"], cwd=sandbox.HERE))
    fixtures = {t["id"]: t for t in sandbox.fixtures()}
    if len(fixtures) != 30 or set(fixtures) != {c["id"] for c in choices}:
        raise ValueError("Task mismatch")
    return [dict(fixtures[c["id"]], **c) for c in choices], skills


def run(tasks, skills, complete, image, model=local_model.MODEL):
    rows, fixes = [], []
    for row, messages, expected in plan(tasks, skills, 3):
        started = time.monotonic()
        result = evaluate(messages, expected, lambda m: complete(m, 32))
        if result["status"] == "BLOCKED":
            raise RuntimeError("Model unavailable")
        rows.append(dict(row, **result, provider="cpu", model=model,
                         seconds=round(time.monotonic()-started, 3)))
        print(row["task"], row["trial"], row["arm"], result["status"], flush=True)
    for task in tasks:
        fix = repair.solve(task, complete, image, skills["angular-ru"])
        if fix["status"] == "BLOCKED":
            raise RuntimeError("Repair unavailable")
        fixes.append(fix)
        print(task["id"], "repair", fix["status"], flush=True)
    return dict(selection=rows, repairs=fixes)


def collect(tasks, skills, parts, commit, model=local_model.MODEL, revision=local_model.REVISION):
    expected = [dict(row, status="PLANNED") for row, _, _ in plan(tasks, skills, 3)]
    rows, fixes = [], []
    for part in parts:
        if part["commit"] != commit or part["revision"] != revision:
            raise ValueError("Mixed revisions")
        rows.extend(part["selection"])
        fixes.extend(part["repairs"])
    if len(fixes) != 30 or {r["task"] for r in fixes} != {t["id"] for t in tasks}:
        raise ValueError("Missing or duplicate repairs")
    if len({r["image"] for r in fixes}) != 1:
        raise ValueError("Mixed Docker images")
    for fix in fixes:
        attempts = fix["attempts"]
        if (not 1 <= len(attempts) <= 2 or fix["status"] != attempts[-1]["status"]
                or any(a["status"] not in ("PASS", "FAIL", "INVALID", "TYPE_ERROR", "RUNTIME_ERROR",
                                           "TIMEOUT", "OUTPUT_LIMIT") for a in attempts)):
            raise ValueError("Invalid repair")
    summary = paired.summarize(expected, rows)
    if summary["status"] != "COMPLETE" or tuple(summary["model"]) != ("cpu", model):
        raise ValueError("Incomplete or invalid comparison")
    return dict(commit=commit, revision=revision, summary=summary, selection=rows, repairs=fixes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official", type=Path)
    parser.add_argument("--shard", type=int, choices=range(SHARDS))
    args = parser.parse_args()
    tasks, skills = inputs(args.official)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if args.shard is not None:
        image = sandbox.image_id()
        result = run(tasks[args.shard::SHARDS], skills, local_model.load(), image)
        result.update(commit=commit, revision=local_model.REVISION)
        out = Path(f"part-{args.shard}.json")
    else:
        parts = [json.loads(Path(f"parts/part-{i}.json").read_text()) for i in range(SHARDS)]
        result = collect(tasks, skills, parts, commit)
        print(json.dumps(result["summary"]))
        print("Repairs passed", sum(f["status"] == "PASS" for f in result["repairs"]), "/ 30")
        out = Path("benchmark.json")
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
