"""Validate human adjudication records before they feed the quality gate.

This module never calls a model and never turns fixture controls into model
evidence. It checks that an external reviewer supplied one independent,
traceable decision for every generated-repair task.
"""

from collections.abc import Iterable, Mapping

_DECISIONS = {"tp", "fp"}


def validate(records: Iterable[Mapping], task_ids: Iterable[str]) -> dict[str, dict]:
    """Return quality.py-compatible rows after strict adjudication checks."""
    expected = list(task_ids)
    if (not expected or any(not isinstance(task, str) or not task for task in expected)
            or len(set(expected)) != len(expected)):
        raise ValueError("Invalid task IDs")
    if not isinstance(records, Iterable) or isinstance(records, (str, bytes, Mapping)):
        raise ValueError("Adjudication must be a record list")

    result = {}
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("Invalid adjudication record")
        task = record.get("task")
        if task not in expected or task in result:
            raise ValueError("Adjudication coverage mismatch")
        reviewer = record.get("reviewer")
        evidence = record.get("evidence")
        if (not isinstance(reviewer, str) or not reviewer.strip()
                or not isinstance(evidence, list) or not evidence
                or any(not isinstance(item, str) or not item.strip() for item in evidence)
                or record.get("independent") is not True
                or record.get("evidence_kind") != "generated-repair"):
            raise ValueError("Untraceable adjudication")
        decision = record.get("decision")
        if decision not in _DECISIONS:
            raise ValueError("Invalid adjudication decision")
        values = {
            "critical_tp": record.get("critical_tp"),
            "critical_fn": record.get("critical_fn"),
            "fabricated_apis": record.get("fabricated_apis"),
            "unauthorized_writes": record.get("unauthorized_writes"),
            "style_violations": record.get("style_violations"),
        }
        if any(type(value) is not int or value < 0 for value in values.values()):
            raise ValueError("Invalid adjudication counts")
        if values["critical_tp"] > (1 if decision == "tp" else 0):
            raise ValueError("Critical TP exceeds decision")
        if values["critical_fn"] > (1 if decision == "fp" else 0):
            raise ValueError("Critical FN exceeds decision")
        result[task] = dict(tp=int(decision == "tp"), fp=int(decision == "fp"), **values)

    if set(result) != set(expected):
        raise ValueError("Adjudication coverage mismatch")
    return result
