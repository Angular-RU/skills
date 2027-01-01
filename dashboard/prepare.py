"""Publish only validated public benchmark measurements, never model answers or logs."""
import json
import re
from pathlib import Path
import sys

from evals.angular import paired


def project(data, run):
    rows, fixes = data["selection"], data["repairs"]
    summary = data["summary"]
    if (not re.fullmatch("[a-f0-9]{40}", data["commit"]) or not str(run).isdigit()
            or not re.fullmatch("[a-f0-9]{40}", data["revision"])
            or summary["status"] != "COMPLETE" or len(fixes) not in (30, 40, 50, 100)
            or len(rows) != 9 * len(fixes)):
        raise ValueError("Incomplete suite")
    model = summary["model"][1]
    if not re.fullmatch("[A-Za-z0-9._/-]{1,100}", model):
        raise ValueError("Invalid model")
    tasks = []
    for fix in fixes:
        name = fix["task"]
        attempts = fix["attempts"]
        if (not re.fullmatch("[a-z0-9-]+", name) or not 1 <= len(attempts) <= 2
                or fix["status"] != attempts[-1]["status"]):
            raise ValueError("Invalid repair")
        item = {"task": name, "checks": {}, "attempts": []}
        for arm in paired.ARMS:
            group = [r for r in rows if r["task"] == name and r["arm"] == arm]
            if len(group) != 3 or {r["trial"] for r in group} != {0,1,2}:
                raise ValueError("Unmatched selection")
            item["checks"][arm] = dict(passed=sum(r["status"]=="PASS" for r in group),
                                       tokens=sum(r["tokens"] for r in group))
        for a in attempts:
            if (a["status"] not in ("PASS","FAIL","TYPE_ERROR","RUNTIME_ERROR","TIMEOUT","OUTPUT_LIMIT","INVALID")
                    or a["edit"] not in ("identifier","expression","body") or type(a["tokens"]) is not int):
                raise ValueError("Unsupported attempt")
            item["attempts"].append({k:a[k] for k in ("status","edit","tokens","seconds")})
        tasks.append(item)
    if len({t["task"] for t in tasks}) != len(fixes):
        raise ValueError("Duplicate task")
    return dict(model=model, commit=data["commit"], revision=data["revision"], run=int(run),
                tasks=sorted(tasks,key=lambda t:t["task"]), intervals=summary["angular_ru_vs"])


if __name__ == "__main__":
    from evals.angular.full import inputs, collect
    raw, official, run = sys.argv[1:]
    data = json.loads(Path(raw).read_text())
    tasks, skills = inputs(Path(official))
    from evals.angular import gguf, local_model
    name = data["summary"]["model"][1]
    if name == local_model.MODEL:
        verified = collect(tasks, skills, [data], data["commit"])
    elif name in {gguf.model(k) for k in gguf.MODELS}:
        verified = collect(tasks, skills, [data], data["commit"], name, data["revision"])
    else:
        raise ValueError("Unsupported benchmark model")
    print(json.dumps(project(verified, run), indent=2, allow_nan=False))
