"""Validate paired uncached native input traces without calling a model.

The validator is deliberately fail-closed: a report is usable only when every
task has the same trials in both variants, cache usage is explicitly disabled,
and model/revision/tool metadata match. It measures observed input and latency;
it does not infer quality or native activation success.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


class TraceError(ValueError):
    """Raised when a trace set cannot support a paired comparison."""


def _percentile(values: list[int | float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise TraceError("empty metric series")
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def _median(values: list[int | float]) -> float:
    ordered = sorted(values)
    if not ordered:
        raise TraceError("empty metric series")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _number(value: Any, name: str, *, minimum: float = 0) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TraceError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise TraceError(f"{name} must be finite and >= {minimum}")
    return value


def _metadata(record: dict[str, Any]) -> tuple[Any, ...]:
    tools = record.get("tools")
    if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in tools):
        raise TraceError("tools must be a list of strings")
    for field in ("model", "revision", "prompt_hash", "skill"):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise TraceError(f"missing {field}")
    return record["model"], record["revision"], tuple(tools)


def _validate_records(records: list[dict[str, Any]]) -> None:
    if not records:
        raise TraceError("trace list is empty")
    groups: dict[tuple[tuple[str, str], str], list[dict[str, Any]]] = defaultdict(list)
    metadata: tuple[Any, ...] | None = None
    prompts = {}

    for record in records:
        if not isinstance(record, dict):
            raise TraceError("each trace must be an object")
        if record.get("cache") != "disabled":
            raise TraceError("cache must be explicitly disabled for every trace")
        current_metadata = _metadata(record)
        if metadata is None:
            metadata = current_metadata
        elif current_metadata != metadata:
            raise TraceError("model, revision and tools must match")
        task = record.get("task_id")
        variant = record.get("variant")
        trial = record.get("trial")
        if not isinstance(task, str) or not task:
            raise TraceError("task_id must be a non-empty string")
        if variant not in {"before", "after"}:
            raise TraceError("variant must be before or after")
        if not isinstance(trial, int) or isinstance(trial, bool) or trial < 1:
            raise TraceError("trial must be a positive integer")
        _number(record.get("input_tokens"), "input_tokens", minimum=1)
        _number(record.get("latency_ms"), "latency_ms", minimum=0)
        identity = (record["skill"], task)
        if prompts.setdefault(identity, record["prompt_hash"]) != record["prompt_hash"]:
            raise TraceError("prompt_hash must match within each skill and task")
        key = (identity, variant)
        if any(item["trial"] == trial for item in groups[key]):
            raise TraceError(f"duplicate trial: {task}/{variant}/{trial}")
        groups[key].append(record)

    tasks = {task for task, _ in groups}
    if not tasks:
        raise TraceError("no tasks found")
    for task in sorted(tasks):
        before = {item["trial"] for item in groups[(task, "before")]}
        after = {item["trial"] for item in groups[(task, "after")]}
        if before != after:
            raise TraceError(f"unpaired trials for task {task}")
        if len(before) < 3:
            raise TraceError(f"task {task} requires at least three paired trials")


def _series(records: list[dict[str, Any]], field: str) -> dict[str, float]:
    values = [_number(item[field], field) for item in records]
    return {"median": _median(values), "p95": _percentile(values, 0.95)}


def audit(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TraceError("input must be an object")
    records = payload.get("traces")
    if not isinstance(records, list):
        raise TraceError("input.traces must be a list")
    _validate_records(records)
    for field in ("model", "revision"):
        if field in payload and payload[field] != records[0][field]:
            raise TraceError(f"conflicting {field}")
    by_skill: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        skill = record.get("skill")
        if not isinstance(skill, str) or not skill:
            raise TraceError("skill must be a non-empty string")
        by_skill[skill].append(record)

    skills: dict[str, Any] = {}
    for skill, skill_records in sorted(by_skill.items()):
        before = [item for item in skill_records if item["variant"] == "before"]
        after = [item for item in skill_records if item["variant"] == "after"]
        before_by_key = {(item["task_id"], item["trial"]): item for item in before}
        after_by_key = {(item["task_id"], item["trial"]): item for item in after}
        if before_by_key.keys() != after_by_key.keys():
            raise TraceError(f"unpaired trials for skill {skill}")
        paired_reductions = [
            (1 - after_by_key[key]["input_tokens"] / before_by_key[key]["input_tokens"]) * 100
            for key in before_by_key
        ]
        skills[skill] = {
            "traces": len(before) + len(after),
            "tasks": len({item["task_id"] for item in skill_records}),
            "before": {
                "input_tokens": _series(before, "input_tokens"),
                "latency_ms": _series(before, "latency_ms"),
            },
            "after": {
                "input_tokens": _series(after, "input_tokens"),
                "latency_ms": _series(after, "latency_ms"),
            },
            "paired_input_reduction": {
                "median": round(_median(paired_reductions), 2),
                "p95": round(_percentile(paired_reductions, 0.95), 2),
            },
        }

    return {
        "status": "PASS",
        "model": records[0]["model"],
        "revision": records[0]["revision"],
        "cache": "disabled",
        "traces": len(records),
        "tasks": len({item["task_id"] for item in records}),
        "skills": skills,
        "note": "Input and latency evidence only; no quality or native activation claim.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_file", type=Path)
    args = parser.parse_args()
    try:
        result = audit(json.loads(args.trace_file.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, TraceError) as error:
        print(f"invalid traces: {error}")
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
