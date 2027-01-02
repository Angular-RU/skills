"""Validate public cross-model learning evidence without calling a model.

The validator keeps causal paired outcomes separate from human ratings. It also
makes framework-version invalidation and unavailable models explicit, so a
partial local run cannot be reported as cross-model evidence.
"""
from collections.abc import Iterable, Mapping
import re

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_AUTH = {"local-public", "approved-public", "blocked"}
_FEEDBACK = {"accept", "reject", "uncertain"}


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {name}")
    return value.strip()


def _nonnegative_int(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid {name}")
    return value


def _paired(value):
    if not isinstance(value, Mapping):
        raise ValueError("Missing paired causal evidence")
    trials = _nonnegative_int(value.get("trials"), "paired trials")
    if trials < 3:
        raise ValueError("At least three paired trials are required")
    baseline = _nonnegative_int(value.get("baseline_success"), "baseline successes")
    candidate = _nonnegative_int(value.get("candidate_success"), "candidate successes")
    if baseline > trials or candidate > trials:
        raise ValueError("Paired successes exceed trials")
    if value.get("same_prompts") is not True or value.get("same_tools") is not True:
        raise ValueError("Paired evidence must use the same prompts and tools")
    return {
        "trials": trials,
        "baseline_success": baseline,
        "candidate_success": candidate,
        "delta": candidate - baseline,
    }


def _feedback(value):
    if not isinstance(value, list) or not value:
        raise ValueError("Human feedback is required")
    result = []
    for row in value:
        if not isinstance(row, Mapping):
            raise ValueError("Invalid human feedback")
        reviewer = _text(row.get("reviewer"), "feedback reviewer")
        evidence = row.get("evidence")
        if (not isinstance(evidence, list) or not evidence
                or any(not isinstance(item, str) or not item.strip() for item in evidence)):
            raise ValueError("Human feedback needs traceable evidence")
        if row.get("independent") is not True or row.get("decision") not in _FEEDBACK:
            raise ValueError("Human feedback must be independent and classified")
        result.append({
            "reviewer": reviewer,
            "decision": row["decision"],
            "evidence": len(evidence),
        })
    return result


def validate(record: Mapping) -> dict:
    """Validate one frozen experiment record and derive its status and cost."""
    if not isinstance(record, Mapping):
        raise ValueError("Experiment must be an object")
    experiment = _text(record.get("experiment"), "experiment")
    model = _text(record.get("model"), "model")
    authorization = _text(record.get("authorization"), "authorization")
    if authorization not in _AUTH:
        raise ValueError("Unsupported authorization")
    revision = _text(record.get("model_revision"), "model revision")
    framework = _text(record.get("framework_version"), "framework version")
    skill = _text(record.get("skill_revision"), "skill revision")
    suite = _text(record.get("suite"), "suite")
    memory = record.get("memory")
    if not isinstance(memory, Mapping):
        raise ValueError("Missing frozen memory")
    digest = _text(memory.get("digest"), "memory digest").lower()
    if not _DIGEST.fullmatch(digest):
        raise ValueError("Memory digest must be SHA-256")
    memory_framework = _text(memory.get("framework_version"), "memory framework version")
    paired = _paired(record.get("paired"))
    feedback = _feedback(record.get("feedback"))
    tokens = _nonnegative_int(record.get("tokens"), "tokens")
    successful_fixes = _nonnegative_int(record.get("successful_fixes"), "successful fixes")
    if successful_fixes > paired["candidate_success"]:
        raise ValueError("Successful fixes exceed paired candidate successes")
    status = _text(record.get("status"), "status")
    if status not in {"complete", "blocked"}:
        raise ValueError("Status must be complete or blocked")
    if status == "blocked":
        _text(record.get("blocked_reason"), "blocked reason")
    if authorization == "blocked" and status != "blocked":
        raise ValueError("Blocked authorization must have blocked status")

    version_valid = memory_framework == framework
    transfer = record.get("transfer")
    if not isinstance(transfer, Mapping):
        raise ValueError("Missing transfer evidence")
    source = _text(transfer.get("source_model"), "transfer source model")
    target = _text(transfer.get("target_model"), "transfer target model")
    if source == target or target != model:
        raise ValueError("Transfer must cross models and target the measured model")
    if transfer.get("same_memory_digest") is not True:
        raise ValueError("Transfer must use the frozen memory digest")
    if _text(transfer.get("memory_digest"), "transfer memory digest").lower() != digest:
        raise ValueError("Transfer memory mismatch")

    return {
        "experiment": experiment,
        "model": model,
        "model_revision": revision,
        "framework_version": framework,
        "skill_revision": skill,
        "suite": suite,
        "authorization": authorization,
        "status": status,
        "version_valid": version_valid,
        "causal": paired,
        "feedback": feedback,
        "tokens": tokens,
        "successful_fixes": successful_fixes,
        "tokens_per_successful_fix": (
            tokens / successful_fixes if successful_fixes else None
        ),
    }


def summarize(records: Iterable[Mapping]) -> dict:
    """Summarize frozen experiments without ranking models from incomplete data."""
    if not isinstance(records, Iterable) or isinstance(records, (str, bytes, Mapping)):
        raise ValueError("Experiments must be a record list")
    rows = [validate(record) for record in records]
    if not rows:
        raise ValueError("At least one experiment is required")
    if len({row["experiment"] for row in rows}) != len(rows):
        raise ValueError("Duplicate experiment")
    blocked = [row["experiment"] for row in rows if row["status"] == "blocked"]
    invalidated = [row["experiment"] for row in rows if not row["version_valid"]]
    missing_cost = [
        row["experiment"] for row in rows
        if row["status"] == "complete" and row["tokens_per_successful_fix"] is None
    ]
    incomplete = blocked + invalidated + missing_cost
    models = sorted({row["model"] for row in rows})
    return {
        "status": "BLOCKED" if blocked else "INCOMPLETE" if incomplete else "PASS",
        "experiments": len(rows),
        "models": models,
        "blocked": blocked,
        "version_invalidated": invalidated,
        "missing_cost": missing_cost,
        "cost_per_successful_fix": {
            row["experiment"]: row["tokens_per_successful_fix"] for row in rows
        },
        "causal_evidence": all(row["causal"]["trials"] >= 3 for row in rows),
        "ratings_are_separate": True,
    }
