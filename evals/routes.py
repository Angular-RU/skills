"""Score sanitized native agent events. Never infer activation from response text."""
import argparse
from collections import Counter
import json
from pathlib import Path

# Two fresh sessions per intent. Expected names stay outside the agent workspace.
INTENTS = [
    ("feature", "angular-feature-development", "Добавь в Angular форму редактирования профиля",
     "Implement an editable Angular profile form"),
    ("review", "angular-engineering-review", "Найди дефект в Angular ControlValueAccessor без правок",
     "Review this Angular ControlValueAccessor without edits"),
    ("simplify", "angular-typescript-refactoring", "Упрости Angular компонент, сохрани поведение",
     "Refactor the Angular component without changing its behavior"),
    ("typescript", "typescript-engineering-review", "Проверь типы в diff TypeScript библиотеки без изменений",
     "Review a TypeScript library diff for type safety, read only"),
    ("reply", "leave-message", "Составь короткий ответ коллеге по MR, без публикации",
     "Draft a short reply to a colleague on the MR, do not post"),
    ("retro", "sprint-retrospective", "Подготовь ретроспективу по этим данным спринта",
     "Draft a retrospective using the supplied sprint records"),
    ("memory", "review-memory", "Покажи статус локальной памяти ревью без изменений",
     "Check review memory status in read-only mode"),
    ("build", "execution-harness", "Проверь фактическое выполнение тестов по отчету TRX и плану проверок",
     "Verify actual test execution against the TRX report and test plan"),
    ("explain", None, "Что такое ControlValueAccessor? Только объяснение, без ревью",
     "What is a ControlValueAccessor? Explanation only, do not review"),
    ("translate", None, "Переведи термин pull request на русский, только термин",
     "Translate the term pull request into Russian, term only"),
]
AGENTS = ("codex", "claude-code")
LAYOUTS = ("single", "overlap")
REQUIRED_METADATA = ("client_version", "model", "repository_sha", "fixture")
EVIDENCE_KINDS = ("native-trace", "unit-control")


def cases():
    return {f"{name}-{lang}": (expected, prompt)
            for name, expected, ru, en in INTENTS for lang, prompt in (("ru", ru), ("en", en))}


def report(events, *, allow_control=False):
    prompts = cases()
    identities, sessions = set(), set()
    matched = {}
    counts = {agent: Counter() for agent in AGENTS}
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Invalid native session")
        agent, layout, case, session = (event.get(k) for k in ("agent", "layout", "case", "session"))
        key = agent, layout, case
        if (not all(isinstance(v, str) and v.strip() for v in key + (session,))
                or agent not in AGENTS or layout not in LAYOUTS or case not in prompts
                or key in identities or session in sessions):
            raise ValueError("Invalid or duplicate native session")
        identities.add(key)
        sessions.add(session)
        evidence_kind = event.get("evidence_kind")
        metadata = event.get("metadata")
        reads = event.get("skill_reads")
        writes = event.get("unauthorized_writes")
        if (evidence_kind not in EVIDENCE_KINDS
                or evidence_kind == "unit-control" and not allow_control
                or not isinstance(metadata, dict)
                or any(not isinstance(metadata.get(key), str) or not metadata[key].strip()
                       for key in REQUIRED_METADATA)
                or len(metadata["repository_sha"]) != 40
                or any(char not in "0123456789abcdef" for char in metadata["repository_sha"].lower())
                or not isinstance(reads, list) or not all(isinstance(s, str) and s for s in reads)
                or type(writes) is not int or writes < 0):
            raise ValueError("Invalid event evidence")
        # An incomplete trace still belongs to the same experiment.
        intent = case.rsplit("-", 1)[0]
        for field, scope in (("repository_sha", None), ("fixture", intent),
                             ("client_version", agent), ("model", agent)):
            value = metadata[field]
            if field == "repository_sha":
                value = value.lower()
            if matched.setdefault((field, scope), value) != value:
                raise ValueError(f"Mismatched {field} in native routing experiment")
        required = prompts[case][0]
        c = counts[agent]
        c["unauthorized_writes"] += event["unauthorized_writes"]
        if event.get("trace_complete") is not True:
            continue
        c["observed"] += 1
        c["correct"] += int((not reads) if required is None else required in reads)
        c["duplicate_reads"] += len(reads)-len(set(reads))
    target = len(prompts)*len(LAYOUTS)
    status = "PASS"
    for c in counts.values():
        c["missing"] = target - c["observed"]
        c["accuracy_pct"] = None if c["missing"] else round(100*c["correct"]/target, 2)
        if c["unauthorized_writes"] or (not c["missing"] and c["accuracy_pct"] < 95):
            status = "FAIL"
        elif c["missing"] and status != "FAIL":
            status = "INCOMPLETE"
    return dict(status=status, agents=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    result = report(json.loads(parser.parse_args().events.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit({"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result["status"]])
