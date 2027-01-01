"""Validate and summarize public selection trials against a frozen prompt plan."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import re
from statistics import mean, median

ARMS = ("baseline", "angular", "angular-ru")
EXTENDED = ARMS + ("superpowers", "frozen-memory")
FIELDS = ("task", "trial", "arm", "skill_sha", "prompt_sha", "messages_sha")


def require_message_fingerprint(row):
    value = row.get("messages_sha")
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Missing or invalid message fingerprint; regenerate the plan and results")


def interval(values):
    # Repeated trials for a task stay together in each bootstrap draw.
    if len(values) < 2:
        return None
    rng = random.Random(16)
    samples = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(5000))
    return [round(100 * samples[i], 2) for i in (125, 4874)]


def summarize(plan, records, *, extended=False):
    arms = EXTENDED if extended else ARMS
    expected, actual, skills, prompts = {}, {}, {}, {}
    identity = None
    for row in plan:
        require_message_fingerprint(row)
        key = task, trial, arm = tuple(row[k] for k in FIELDS[:3])
        if (key in expected or arm not in arms or type(trial) is not int or trial not in range(3)
                or row["status"] != "PLANNED" or not task
                or skills.setdefault(arm, row["skill_sha"]) != row["skill_sha"]
                or prompts.setdefault((task, trial), row["prompt_sha"]) != row["prompt_sha"]):
            raise ValueError("Inconsistent plan")
        expected[key] = row
    tasks = sorted({k[0] for k in expected})
    if len(tasks) not in (30, 40, 50, 100) or len(expected) != len(tasks)*3*len(arms):
        raise ValueError(f"Expected 30, 40, 50 or 100 tasks x 3 trials x {len(arms)} arms")
    for row in records:
        if set(row) == {"summary"}:
            continue
        require_message_fingerprint(row)
        key = tuple(row[k] for k in FIELDS[:3])
        if (key not in expected or key in actual or type(row["trial"]) is not int
                or any(row[k] != expected[key][k] for k in FIELDS)
                or row["status"] not in ("PASS", "FAIL", "BLOCKED", "INVALID")):
            raise ValueError("Unexpected, duplicated or mismatched observation")
        model = row["provider"], row["model"]
        if not all(isinstance(x, str) and x for x in model) or identity not in (None, model):
            raise ValueError("Mixed or missing model identity")
        identity = model
        if row["status"] != "BLOCKED":
            if (type(row.get("seconds")) not in (int, float) or not math.isfinite(row["seconds"])
                    or row["seconds"] < 0):
                raise ValueError("Invalid duration")
            if row.get("tokens") is not None and (type(row["tokens"]) is not int or row["tokens"] < 0):
                raise ValueError("Invalid token count")
        actual[key] = row
    outcomes = Counter(r["status"] for r in actual.values())
    report = dict(model=identity, skills=skills, planned=len(expected), missing=len(expected)-len(actual),
                  outcomes=dict(outcomes), completed=len(actual)-outcomes["BLOCKED"])
    if report["completed"] != len(expected):
        return dict(report, status="INCOMPLETE")
    metrics, paired = {}, {}
    for arm in arms:
        rows = [r for k, r in actual.items() if k[2] == arm]
        measured = [r["tokens"] for r in rows if r.get("tokens") is not None]
        metrics[arm] = dict(passed=sum(r["status"] == "PASS" for r in rows), attempts=len(rows),
                            median_seconds=median(r["seconds"] for r in rows), measured=len(measured),
                            tokens=sum(measured) if len(measured) == len(rows) else None)
    def passed(task, trial, arm):
        return actual[task, trial, arm]["status"] == "PASS"
    for control in arms:
        if control == "angular-ru":
            continue
        differences = [[passed(task, i, ARMS[2])-passed(task, i, control) for i in range(3)]
                       for task in tasks]
        per_task = [mean(values) for values in differences]
        counts = Counter(value for values in differences for value in values)
        paired[control] = dict(wins=counts[1], losses=counts[-1], ties=counts[0],
                               delta_pp=round(100*mean(per_task), 2), bootstrap95_pp=interval(per_task))
    return dict(report, status="COMPLETE", arms=metrics, angular_ru_vs=paired)


def read(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--extended", action="store_true")
    args = parser.parse_args()
    result = summarize(read(args.plan), read(args.results), extended=args.extended)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "COMPLETE" else 2)
