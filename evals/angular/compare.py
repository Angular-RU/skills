"""Explicit entry-point comparison. Run from the repository root with -m."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import time

from evals.run import ROOT, PROVIDERS, call_model, decode

OFFICIAL = "6e8b34fb62518f40b4988f9c4bc037896f73024786d262acf2afa6fca25ca83e"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def plan(tasks, skills, trials, *, balanced=False):
    tasks = list(tasks)
    for task in tasks:
        candidates = task["candidates"]
        if (
            len(candidates) != 3
            or not all(isinstance(candidate, str) and candidate.strip() for candidate in candidates)
            or len({candidate.strip() for candidate in candidates}) != 3
        ):
            raise ValueError(f"{task['id']}: expected three distinct candidates")
    for trial in range(trials):
        for task in tasks:
            rng = random.Random(f"{trial}/{task['id']}")
            order = list(range(3))
            if balanced:
                # Rotate a single permutation so each answer appears once at A, B and C.
                random.Random(f"0/{task['id']}").shuffle(order)
                order = order[trial % 3:] + order[:trial % 3]
            else:
                rng.shuffle(order)
            choices = dict(zip("ABC", [task["candidates"][i] for i in order]))
            request = json.dumps({"task": task["request"], "options": choices})
            arms = list(skills)
            rng.shuffle(arms)
            for arm in arms:
                instruction = ("Angular 22, RxJS 7.8. Select the implementation meeting the contract. "
                               "All referenced APIs are imported. Do not use tools. "
                               'Return only JSON {"choice":"A"} with A, B or C.')
                messages = [{"role": "system", "content": skills[arm] + "\n" + instruction},
                            {"role": "user", "content": request}]
                row = dict(task=task["id"], trial=trial, arm=arm, skill_sha=digest(skills[arm]),
                           prompt_sha=digest(request),
                           messages_sha=digest(json.dumps(messages, sort_keys=True)))
                yield row, messages, "ABC"[order.index(1)]


def evaluate(messages, expected, complete):
    try:
        raw, usage = complete(messages)
    except (RuntimeError, OSError, ValueError, IndexError, KeyError, TypeError):
        return dict(status="BLOCKED")
    try:
        result = decode(raw)
        valid = set(result) == {"choice"} and result["choice"] in ("A", "B", "C")
    except (ValueError, TypeError):
        valid = False
    return dict(status=("PASS" if result["choice"] == expected else "FAIL") if valid else "INVALID",
                tokens=usage.get("total_tokens") if isinstance(usage, dict) else None)


SUPERPOWERS = "4dde5f76c1be1fa303299b7396dfe628ea91ed46e77287886894192647ef7ea8"
PUBLIC_MEMORY = (
    "Review notes v1. Trace state across a second interaction. Check cleanup on destruction. "
    "Check both the returned value and side effects. Preserve behavior outside the request."
)


def extended_skills(skills, debugging):
    if digest(debugging) != SUPERPOWERS:
        raise ValueError("Unexpected Superpowers revision")
    return {**skills, "superpowers": debugging,
            "frozen-memory": skills["angular-ru"] + "\n" + PUBLIC_MEMORY}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official", type=Path)
    parser.add_argument("--superpowers", type=Path, help="Enable five matched arms")
    parser.add_argument("--cpu", action="store_true", help="Use the pinned local Qwen model")
    parser.add_argument("--provider", choices=PROVIDERS)
    parser.add_argument("--model")
    parser.add_argument("--case")
    parser.add_argument("--trials", type=int, choices=range(1, 4), default=1)
    args = parser.parse_args()
    if args.cpu and (args.provider or args.model):
        parser.error("CPU uses a fixed local model")
    if args.superpowers and args.provider:
        parser.error("Extended comparisons support offline planning and CPU only")
    official = args.official.read_text(encoding="utf-8")
    if digest(official) != OFFICIAL:
        parser.error("Unexpected official skill revision")
    skills = {"baseline": "", "angular": official,
              "angular-ru": (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8")}
    if args.superpowers:
        skills = extended_skills(skills, args.superpowers.read_text(encoding="utf-8"))
    tasks = json.loads(subprocess.check_output(["node", str(Path(__file__).with_name("verify.ts")), "--json"]))
    if args.case:
        tasks = [task for task in tasks if task["id"] == args.case]
        if not tasks:
            parser.error("Unknown case")
    if args.provider:
        _, env, default = PROVIDERS[args.provider]
        model = args.model or default
        if not model or not os.getenv(env):
            parser.error("Missing model or API key")
        def complete(messages):
            return call_model(args.provider, model, os.environ[env], messages)
    elif args.cpu:
        from . import local_model
        model = local_model.MODEL + "@" + local_model.REVISION
        generate = local_model.load()
        def complete(messages):
            return generate(messages, 32)
    counts = {arm: {"passed": 0, "completed": 0} for arm in skills}
    for row, messages, expected in plan(tasks, skills, args.trials):
        if args.provider or args.cpu:
            start = time.monotonic()
            result = evaluate(messages, expected, complete)
            row.update(result, provider=args.provider or "cpu", model=model, seconds=round(time.monotonic()-start, 3))
            if result["status"] == "BLOCKED":
                print(json.dumps(row), flush=True)
                raise SystemExit("Incomplete run. No comparison.")
            counts[row["arm"]]["completed"] += 1
            counts[row["arm"]]["passed"] += result["status"] == "PASS"
        else:
            row.update(status="PLANNED")
        print(json.dumps(row), flush=True)
    if args.provider or args.cpu:
        print(json.dumps({"summary": counts}))


if __name__ == "__main__":
    main()
