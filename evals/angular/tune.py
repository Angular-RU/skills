"""Screen small additive instructions on training tasks only. Never write skills."""
from collections import Counter
import json

from . import local_model, partition, regression
from .compare import digest, evaluate, plan

HINTS = {
    "contract": "For implementation choices, check every option against the full contract before deciding.",
    "effects": "For implementation choices, check return values, state changes and side effects of each option.",
}


def training_tasks(tasks):
    split = partition.load()
    if [t["id"] for t in tasks] != split["train"] + split["held_out"]:
        raise ValueError("Suite differs from frozen partition")
    return tasks[:len(split["train"])]


def screen(tasks, entry, complete):
    train = training_tasks(tasks)
    if not entry.strip():
        raise ValueError("Missing base skill")
    arms = {"baseline": "", "base": entry}
    arms.update({name: entry.rstrip() + "\n\n" + hint + "\n" for name, hint in HINTS.items()})
    scores = {name: Counter() for name in arms}
    tokens = Counter()
    for row, messages, expected in plan(train, arms, 3, balanced=True):
        result = evaluate(messages, expected, lambda m: complete(m, 32))
        usage = result.get("tokens")
        if result["status"] == "BLOCKED" or type(usage) is not int or usage <= 0:
            raise RuntimeError("Incomplete training evidence")
        arm = row["arm"]
        scores[arm][row["task"]] += int(result["status"] == "PASS")
        tokens[arm] += usage
    totals = {name: sum(counts.values()) for name, counts in scores.items()}
    eligible = [name for name in HINTS if totals[name] > totals["base"]
                and all(scores[name][t["id"]] >= max(scores["base"][t["id"]], scores["baseline"][t["id"]])
                        for t in train)]
    winner = min(eligible, key=lambda name: (-totals[name], tokens[name], name), default=None)
    return dict(stage="train-only", trials_per_arm=3 * len(train), correct=totals,
                tokens=dict(tokens), proposal=HINTS.get(winner), winner=winner,
                skill_sha={name: digest(value) for name, value in arms.items()})


if __name__ == "__main__":
    report = screen(regression.suite(), regression.SKILL.read_text(encoding="utf-8"), local_model.load())
    print(json.dumps(dict(report, model=local_model.MODEL, revision=local_model.REVISION), sort_keys=True))
