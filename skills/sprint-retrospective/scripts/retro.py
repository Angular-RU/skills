"""Validate normalized sprint evidence, calculate metrics and maintain opt-in local history."""
import argparse
from collections import Counter
from contextlib import closing
from html import escape
from datetime import date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SOURCES = {"time", "jira", "slack", "wiki", "whiteboard", "gitlab", "github", "calendar"}
KINDS = {"planned", "added", "completed", "reopened", "removed", "blocker", "review-delay",
         "ci-failure", "requirement-change", "decision", "improvement", "dependency", "incident"}
PATTERNS = {"scope-change", "review-delay", "ci-instability", "dependency", "unclear-requirements",
            "excess-wip", "regression", "missing-evidence", "communication", "automation"}
MAX_BYTES = 8 * 1024 * 1024
CAPABILITIES = {
    "time": {"list", "history", "threads"},
    "slack": {"list", "history", "threads"},
    "jira": {"list", "history", "changes", "comments"},
    "wiki": {"list", "history"},
    "whiteboard": {"list", "history"},
    "gitlab": {"list", "history", "reviews", "ci"},
    "github": {"list", "history", "reviews", "ci"},
    "calendar": {"list", "history"},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_fields(value, required, optional=()):
    require(isinstance(value, dict) and set(required) <= value.keys()
            and value.keys() <= set(required) | set(optional), "Unexpected or missing fields")


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value),
            "Invalid identifier")
    return value


def short(value):
    require(isinstance(value, str) and 0 < len(value.strip()) <= 500 and value.isprintable(),
            "Invalid short text")
    return value


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "Expected ISO date")
    return date.fromisoformat(value)


def objects(value, limit=50000):
    require(isinstance(value, list) and len(value) <= limit, "Expected bounded list")
    return value


def unique_ids(items):
    result = {}
    for value in items:
        key = identifier(value["id"])
        require(key not in result, "Duplicate identifier")
        result[key] = value
    return result


def period(data):
    timezone = ZoneInfo(data.get("timezone", "UTC"))
    today = day(data["as_of"]) if "as_of" in data else datetime.now(timezone).date()
    if "period" not in data:
        return today - timedelta(days=13), today + timedelta(days=1), timezone
    object_fields(data["period"], ("start", "end"))
    start, end = day(data["period"]["start"]), day(data["period"]["end"])
    require(start < end <= today + timedelta(days=1), "Invalid period")
    return start, end, timezone


def collection_plan(data):
    """Plan scoped reads from capabilities discovered by the host agent.

    Tool descriptors are opaque identifiers, never executable instructions.
    The host still verifies the actual ACL, tool semantics and allowed scope.
    """
    object_fields(data, ("scopes", "tools"))
    scopes = unique_ids(objects(data["scopes"], 1000))
    tools = objects(data["tools"], 1000)
    by_scope = {key: {} for key in scopes}
    for scope in scopes.values():
        object_fields(scope, ("id", "source"))
        require(scope["source"] in SOURCES, "Unknown source")
    for tool in tools:
        object_fields(tool, ("id", "source", "scope", "capabilities", "access"))
        identifier(tool["id"])
        scope = scopes.get(identifier(tool["scope"]))
        require(scope and tool["source"] == scope["source"], "Tool outside selected scope")
        require(tool["access"] in ("read-only", "write", "unknown"), "Unknown access")
        capabilities = objects(tool["capabilities"], 10)
        require(all(cap in CAPABILITIES[tool["source"]] for cap in capabilities),
                "Unknown capability")
        if tool["access"] != "read-only":
            continue
        for capability in capabilities:
            by_scope[tool["scope"]].setdefault(capability, set()).add(tool["id"])
    result = []
    for key, scope in sorted(scopes.items()):
        selected = by_scope[key]
        required = CAPABILITIES[scope["source"]]
        result.append(dict(id=key, source=scope["source"],
                           status="ready" if required <= selected.keys() else "partial" if selected else "missing",
                           missing=sorted(required - selected.keys()),
                           reads={cap: sorted(ids) for cap, ids in sorted(selected.items())}))
    return {"scopes": result, "unlisted_sources": sorted(SOURCES - {row["source"] for row in scopes.values()})}


def coverage_record(record):
    object_fields(record, ("id", "source", "status", "pages"), ("parent",))
    if "parent" in record:
        identifier(record["parent"])
    identifier(record["id"])
    require(record["source"] in SOURCES, "Unknown source")
    status = record["status"]
    require(status in ("complete", "partial", "blocked", "missing"), "Unknown coverage state")
    pages = objects(record["pages"])
    ids = set()
    for i, page in enumerate(pages):
        object_fields(page, ("id", "next"))
        key = identifier(page["id"])
        require(key not in ids, "Repeated page")
        ids.add(key)
        if page["next"] is not None:
            identifier(page["next"])
        if i:
            require(pages[i - 1]["next"] == key, "Broken page chain")
    if status == "complete":
        require(pages and pages[-1]["next"] is None, "Incomplete pagination")
    if status == "missing":
        require(not pages, "Missing source has pages")


def link(value):
    require(isinstance(value, str) and len(value) <= 2048 and value.isprintable(), "Invalid evidence link")
    require(re.fullmatch(r"[!-~]+", value) and not re.search(r'[<>"\\]', value), "Invalid evidence link")
    parsed = urlsplit(value)
    require(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
            and not parsed.query and not parsed.fragment, "Evidence link must be canonical HTTPS")
    require(not re.search(r"(?i)(?:token|password|secret|api[_-]?key)[:=]", value), "Unsafe link")
    return value


def event_record(row, sources, start, end, timezone):
    object_fields(row, ("id", "item", "at", "kind", "evidence"), ("pattern",))
    identifier(row["id"])
    identifier(row["item"])
    require(row["kind"] in KINDS and row.get("pattern") in PATTERNS | {None}, "Unknown observation type")
    require(isinstance(row["at"], str), "Invalid timestamp")
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", row["at"]), "Expected ISO datetime")
    at = datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
    require(at.tzinfo is not None, "Timestamp needs timezone")
    local = at.astimezone(timezone).date()
    require(local < end and (local >= start or row["kind"] == "planned"), "Event outside period")
    refs = set()
    for ref in objects(row["evidence"], 1000):
        object_fields(ref, ("coverage", "page", "url"))
        source = sources.get(identifier(ref["coverage"]))
        require(source and source["status"] in ("partial", "complete"), "Uncollected evidence")
        require(identifier(ref["page"]) in {page["id"] for page in source["pages"]}, "Evidence without a retrieved page")
        refs.add((ref["coverage"], ref["page"], link(ref["url"])))
    require(refs, "Missing evidence")
    return (at.isoformat(), row["item"], row["kind"], row.get("pattern")), refs


def merge_events(rows, sources, start, end, timezone):
    events, conflicts = {}, set()
    for row in objects(rows):
        signature, refs = event_record(row, sources, start, end, timezone)
        key = row["id"]
        # Compare absolute instants, not differently formatted timezone offsets.
        signature = (datetime.fromisoformat(signature[0]).astimezone(ZoneInfo("UTC")).isoformat(), *signature[1:])
        if key in events:
            if signature != events[key][0]:
                conflicts.add(key)
            else:
                events[key][1].update(refs)
        else:
            events[key] = (signature, refs)
    for key in conflicts:
        del events[key]
    return [
        dict(id=key, at=sig[0], item=sig[1], kind=sig[2], pattern=sig[3],
             evidence=[dict(coverage=c, page=p, url=u) for c, p, u in sorted(refs)])
        for key, (sig, refs) in sorted(events.items(), key=lambda pair: (pair[1][0][0], pair[0]))
    ], sorted(conflicts)


def findings_records(rows, ids):
    result = []
    for row in objects(rows, 1000):
        object_fields(row, ("id", "type", "statement", "evidence", "impact", "alternatives", "confidence", "question"))
        identifier(row["id"])
        for field in ("statement", "impact", "question"):
            short(row[field])
        for alternative in objects(row["alternatives"], 10):
            short(alternative)
        refs = objects(row["evidence"], 100)
        require(len(refs) == len(set(refs)) and all(ref in ids for ref in refs), "Unsupported claim")
        require(row["type"] in ("FACT", "INFERENCE", "HYPOTHESIS", "UNKNOWN"), "Unknown claim type")
        require(row["confidence"] in ("low", "medium", "high"), "Invalid confidence")
        if row["type"] == "UNKNOWN":
            require(row["confidence"] == "low", "Unknown claim must be low confidence")
        else:
            require(refs, "Claim needs evidence")
        if row["type"] == "HYPOTHESIS":
            require(row["alternatives"] and row["confidence"] != "high", "Hypothesis needs alternatives and calibrated confidence")
        result.append(row)
    unique_ids(result)
    return result


def actions_records(rows, ids, findings):
    result = []
    for row in objects(rows, 5):
        object_fields(row, ("id", "problem", "action", "expected", "status", "outcome", "evidence"),
                      ("owner", "due", "criterion", "verification"))
        identifier(row["id"])
        require(row["problem"] in findings, "Unknown action problem")
        for field in ("action", "expected"):
            short(row[field])
        require(row["status"] in ("proposed", "agreed", "done", "cancelled"), "Invalid action status")
        require(row["outcome"] in ("unknown", "effective", "ineffective"), "Invalid outcome")
        for field in ("owner", "criterion", "verification"):
            if field in row:
                short(row[field])
        if "due" in row:
            day(row["due"])
        if row["status"] in ("agreed", "done"):
            for field in ("owner", "criterion", "verification"):
                short(row.get(field))
            day(row.get("due"))
        refs = objects(row["evidence"], 100)
        require(all(ref in ids for ref in refs), "Unsupported action outcome")
        if row["outcome"] != "unknown":
            require(row["status"] == "done" and refs, "Outcome requires completed action and evidence")
        result.append(row)
    unique_ids(result)
    return result


def delivery(events):
    planned, added, states, conflicts = set(), set(), {}, set()
    state_at = {}
    for row in events:
        item, kind = row["item"], row["kind"]
        if kind == "planned":
            planned.add(item)
        elif kind == "added":
            added.add(item)
        if kind in {"planned", "added", "completed", "reopened", "removed"}:
            state = "open" if kind in {"planned", "added", "reopened"} else kind
            if state_at.get(item) == row["at"] and states[item] != state:
                conflicts.add(item)
            states[item] = state
            state_at[item] = row["at"]
    known = (planned | added) - conflicts
    return dict(planned=len(planned - conflicts), completed_planned=sum(states[i] == "completed" for i in planned - conflicts),
                carried=sum(states[i] == "open" for i in planned - conflicts),
                removed=sum(states[i] == "removed" for i in planned - conflicts),
                unplanned=len(added - planned - conflicts),
                completed_unplanned=sum(states[i] == "completed" for i in added - planned - conflicts),
                unscoped=len(states.keys() - known - conflicts), conflicts=sorted(conflicts))


def schema_check(data):
    """Use the declared JSON Schema when available; never treat an unavailable validator as PASS."""
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError:
        return "structural-only"
    schema = json.loads((Path(__file__).resolve().parent.parent / "schemas/input.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    if not validator.is_valid(data):
        raise ValueError("JSON Schema validation failed")
    return "validated"


def analyze(data):
    schema_status = schema_check(data)
    object_fields(data, ("coverage", "events"), ("period", "as_of", "timezone", "findings", "actions"))
    start, end, timezone = period(data)
    coverage = objects(data["coverage"])
    for row in coverage:
        coverage_record(row)
    sources = unique_ids(coverage)
    for row in coverage:
        visited = {row["id"]}
        parent = row.get("parent")
        while parent is not None:
            require(parent not in visited and parent in sources, "Invalid nested coverage")
            visited.add(parent)
            require(sources[parent]["source"] == row["source"], "Nested coverage source mismatch")
            parent = sources[parent].get("parent")
    events, conflicts = merge_events(data["events"], sources, start, end, timezone)
    ids = {row["id"] for row in events}
    findings = findings_records(data.get("findings", []), ids)
    actions = actions_records(data.get("actions", []), ids, {row["id"] for row in findings})
    metrics = delivery(events)
    unlisted = sorted(SOURCES - {row["source"] for row in coverage})
    if not events:
        status = "BLOCKED"
    elif schema_status != "validated" or unlisted or conflicts or metrics["conflicts"] or metrics["unscoped"] or any(row["status"] != "complete" for row in coverage):
        status = "PARTIAL"
    else:
        status = "PASS"
    return dict(status=status, schema=schema_status, period={"start": start.isoformat(), "end": end.isoformat(), "timezone": str(timezone)},
                coverage=coverage, unlisted_sources=unlisted, events=events, conflicts=conflicts, delivery=metrics,
                patterns=dict(Counter(row["pattern"] for row in events if row["pattern"])),
                findings=findings, actions=actions)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def history_path(team):
    identifier(team)
    cwd = Path.cwd().resolve()
    root = next((p for p in (cwd, *cwd.parents) if (p / ".git").exists()), None)
    require(root is not None, "Run from a Git checkout")
    directory = Path.home() / ".sprint-retrospective" / digest(str(root) + "\0" + team)
    path = directory / "history.sqlite3"
    require(not any(p.is_symlink() for p in (directory.parent, directory, path)), "Refusing symlinked history")
    return path


SCHEMA_V1 = """
CREATE TABLE retrospectives(id TEXT PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL,
 status TEXT NOT NULL, metrics TEXT NOT NULL);
CREATE TABLE source_coverage(retro TEXT REFERENCES retrospectives ON DELETE CASCADE,
 id TEXT, source TEXT, status TEXT, pages INTEGER, PRIMARY KEY(retro,id));
CREATE TABLE observations(retro TEXT REFERENCES retrospectives ON DELETE CASCADE,
 id TEXT, kind TEXT, pattern TEXT, at TEXT, PRIMARY KEY(retro,id));
CREATE TABLE evidence(retro TEXT, observation TEXT, source TEXT, ref TEXT,
 PRIMARY KEY(retro,observation,source,ref), FOREIGN KEY(retro,observation)
 REFERENCES observations(retro,id) ON DELETE CASCADE);
CREATE TABLE action_items(retro TEXT REFERENCES retrospectives ON DELETE CASCADE,
 id TEXT, status TEXT, outcome TEXT, PRIMARY KEY(retro,id));
"""
SCHEMA_V2 = """
CREATE TABLE user_feedback(pattern TEXT, event TEXT, verdict TEXT, recorded TEXT,
 PRIMARY KEY(pattern,event));
"""


def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    require(version <= 4, "Unsupported database version")
    if version < 1:
        db.executescript("BEGIN IMMEDIATE;" + SCHEMA_V1 + "PRAGMA user_version=1; COMMIT;")
    if version < 2:
        db.executescript("BEGIN IMMEDIATE;" + SCHEMA_V2 + "PRAGMA user_version=2; COMMIT;")
    if version < 3:
        db.executescript("BEGIN IMMEDIATE; ALTER TABLE action_items ADD COLUMN due TEXT;"
                         "PRAGMA user_version=3; COMMIT;")
    if version < 4:
        db.executescript("""BEGIN IMMEDIATE;
CREATE TABLE hypotheses(retro TEXT REFERENCES retrospectives ON DELETE CASCADE,
 id TEXT, event TEXT, PRIMARY KEY(retro,id,event));
CREATE TABLE hypothesis_feedback(id TEXT, event TEXT, verdict TEXT, recorded TEXT,
 PRIMARY KEY(id,event));
PRAGMA user_version=4; COMMIT;""")


def connect(path, write):
    db = sqlite3.connect(path.as_uri() + ("?mode=rwc" if write else "?mode=ro"), uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    try:
        if write:
            db.execute("PRAGMA secure_delete=ON")
            migrate(db)
        else:
            require(db.execute("PRAGMA user_version").fetchone()[0] == 4, "History needs an approved migration")
        return db
    except (ValueError, sqlite3.Error):
        db.close()
        raise


def save(db, report, retain_days, today=None):
    today = today or date.today()
    key = digest(json.dumps(report["period"], sort_keys=True))
    cutoff = (today - timedelta(days=retain_days)).isoformat()
    # Persist counts, not conflict IDs or arbitrary strings.
    metrics = {k: v for k, v in report["delivery"].items() if type(v) is int}
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM retrospectives WHERE id=?", (key,))
        db.execute("INSERT INTO retrospectives VALUES(?,?,?,?,?)",
                   (key, report["period"]["start"], report["period"]["end"], report["status"], json.dumps(metrics)))
        for row in report["coverage"]:
            db.execute("INSERT INTO source_coverage VALUES(?,?,?,?,?)",
                       (key, digest(row["id"]), row["source"], row["status"], len(row["pages"])))
        for row in report["events"]:
            # Pattern categories are enumerated, never arbitrary user text.
            db.execute("INSERT INTO observations VALUES(?,?,?,?,?)",
                       (key, digest(row["id"]), row["kind"], row["pattern"], row["at"]))
            for ref in row["evidence"]:
                # Page provenance stays in the current report, not in history.
                db.execute("INSERT INTO evidence VALUES(?,?,?,?) "
                           "ON CONFLICT(retro,observation,source,ref) DO NOTHING",
                           (key, digest(row["id"]), digest(ref["coverage"]), digest(ref["url"])))
        for row in report["findings"]:
            if row["type"] == "HYPOTHESIS":
                for event in row["evidence"]:
                    db.execute("INSERT INTO hypotheses VALUES(?,?,?)",
                               (key, digest(row["id"]), digest(event)))
        for row in report["actions"]:
            db.execute("INSERT INTO action_items VALUES(?,?,?,?,?)",
                       (key, digest(row["id"]), row["status"], row["outcome"], row.get("due")))
        db.execute("DELETE FROM retrospectives WHERE end<=?", (cutoff,))
        db.execute("DELETE FROM user_feedback WHERE recorded<? OR NOT EXISTS "
                   "(SELECT 1 FROM observations WHERE id=event AND pattern=user_feedback.pattern)", (cutoff,))
        db.execute("DELETE FROM hypothesis_feedback WHERE recorded<? OR NOT EXISTS "
                   "(SELECT 1 FROM hypotheses h WHERE h.id=hypothesis_feedback.id AND h.event=hypothesis_feedback.event)",
                   (cutoff,))
    return {"saved": True, "status": report["status"]}


def feedback(db, data):
    object_fields(data, ("pattern", "verdict", "evidence"), ("hypothesis",))
    require(data["pattern"] in PATTERNS and data["verdict"] in ("confirmed", "rejected"), "Invalid feedback")
    refs = {digest(identifier(key)) for key in objects(data["evidence"], 100)}
    require(refs, "Feedback requires observed events")
    hypothesis = digest(identifier(data["hypothesis"])) if "hypothesis" in data else None
    with db:
        db.execute("BEGIN IMMEDIATE")
        for ref in refs:
            require(db.execute("SELECT 1 FROM observations WHERE id=? AND pattern=?", (ref, data["pattern"])).fetchone(),
                    "Feedback requires a matching observation")
            if hypothesis:
                require(db.execute("SELECT 1 FROM hypotheses WHERE id=? AND event=?", (hypothesis, ref)).fetchone(),
                        "Feedback needs evidence for the identified hypothesis")
                db.execute("INSERT INTO hypothesis_feedback VALUES(?,?,?,?) "
                           "ON CONFLICT(id,event) DO UPDATE SET verdict=excluded.verdict,recorded=excluded.recorded",
                           (hypothesis, ref, data["verdict"], date.today().isoformat()))
            db.execute("INSERT INTO user_feedback VALUES(?,?,?,?) "
                       "ON CONFLICT(pattern,event) DO UPDATE SET verdict=excluded.verdict,recorded=excluded.recorded",
                       (data["pattern"], ref, data["verdict"], date.today().isoformat()))
    return {"recorded": len(refs)}


def history(db, before=None):
    observations = [dict(row) for row in db.execute(
        "SELECT pattern,COUNT(DISTINCT retro) AS periods,COUNT(DISTINCT o.id) AS events FROM observations o "
        "JOIN retrospectives r ON o.retro=r.id WHERE pattern IS NOT NULL AND (? IS NULL OR r.end<=?) "
        "GROUP BY pattern ORDER BY periods DESC,pattern", (before,before))]
    feedback_rows = [dict(row) for row in db.execute(
        "SELECT f.pattern,f.verdict,COUNT(*) AS events FROM user_feedback f "
        "WHERE EXISTS (SELECT 1 FROM observations o JOIN retrospectives r ON o.retro=r.id "
        "WHERE o.id=f.event AND o.pattern=f.pattern AND (? IS NULL OR r.end<=?)) "
        "GROUP BY f.pattern,f.verdict", (before,before))]
    actions = [dict(row) for row in db.execute(
        "SELECT a.id,r.start,r.end,a.status,a.outcome,a.due FROM action_items a JOIN retrospectives r "
        "ON a.retro=r.id WHERE (? IS NULL OR r.end<=?) ORDER BY r.end,r.start,a.id", (before,before))]
    hypotheses = [dict(row) for row in db.execute(
        "SELECT f.id,f.event,f.verdict FROM hypothesis_feedback f WHERE EXISTS "
        "(SELECT 1 FROM hypotheses h JOIN retrospectives r ON h.retro=r.id "
        "WHERE h.id=f.id AND h.event=f.event AND (? IS NULL OR r.end<=?))", (before,before))]
    return {"enabled": bool(db.execute("SELECT 1 FROM retrospectives LIMIT 1").fetchone()), "patterns": observations, "feedback": feedback_rows, "actions": actions,
            "hypothesis_feedback": hypotheses,
            "periods": [dict(row) for row in db.execute(
                "SELECT start,end,status,metrics FROM retrospectives ORDER BY end,start")]}


def prioritize(report, previous):
    """Apply confirmed history as a ranking signal, never as new evidence."""
    rejected = {row["pattern"] for row in previous["feedback"] if row["verdict"] == "rejected"}
    counts = {row["pattern"]: row["periods"] for row in previous["patterns"]}
    patterns = sorted([
        {"pattern": pattern, "observed": number, "prior_periods": counts.get(pattern, 0),
         "requires_new_evidence": pattern in rejected}
        for pattern, number in report["patterns"].items()
    ], key=lambda row: (row["requires_new_evidence"], -row["prior_periods"], -row["observed"], row["pattern"]))
    latest = {row["id"]: row for row in previous["actions"]}
    current = {digest(row["id"]): row for row in report["actions"]}
    follow_up = []
    for key, row in latest.items():
        if row["status"] in ("proposed", "cancelled") or row["outcome"] != "unknown":
            continue
        observed = current.get(key)
        follow_up.append({"id": key, "previous_status": row["status"], "due": row["due"],
                          "current_status": observed["status"] if observed else "unknown",
                          "outcome": observed["outcome"] if observed else "unknown",
                          "follow_up_required": observed is None or (observed["status"] != "cancelled"
                                                                    and observed["outcome"] == "unknown")})
    prior_rejections = {}
    for row in previous.get("hypothesis_feedback", []):
        if row["verdict"] == "rejected":
            prior_rejections.setdefault(row["id"], set()).add(row["event"])
    hypothesis_checks = []
    for row in report["findings"]:
        if row["type"] != "HYPOTHESIS":
            continue
        rejected_events = prior_rejections.get(digest(row["id"]))
        if rejected_events:
            new_evidence = {digest(key) for key in row["evidence"]} - rejected_events
            hypothesis_checks.append({"id": row["id"], "status": "needs-review" if new_evidence else "suppress",
                                      "new_evidence_count": len(new_evidence)})
    return {"patterns": patterns, "previous_actions": follow_up, "hypotheses": hypothesis_checks}


def render(report, board=False):
    """Render a reviewable Markdown draft; never interpret source text as commands."""
    def safe(value):
        return escape(str(value)).replace("[", "&#91;").replace("]", "&#93;").replace("!", "&#33;").replace("`", "&#96;")
    event_links = {event["id"]: [ref["url"] for ref in event["evidence"]] for event in report["events"]}
    def links(ids):
        return ", ".join("[источник](" + url.replace("(", "%28").replace(")", "%29") + ")"
                         for url in sorted({url for key in ids for url in event_links[key]}))
    text = ["# " + ("Доска ретроспективы (черновик)" if board else "Ретроспектива (черновик)"),
            f"{report['period']['start']} .. {report['period']['end']} (не включая конец)",
            f"Статус: **{report['status']}**; JSON Schema: {report['schema']}", "## Покрытие"]
    for row in report["coverage"]:
        text.append(f"- {safe(row['source'])} / {safe(row['id'])}: {row['status']}")
    if report["unlisted_sources"]:
        text.append("- Не проверены: " + ", ".join(report["unlisted_sources"]))
    if report["conflicts"]:
        text.append("- Противоречивых событий: " + str(len(report["conflicts"])))
    text += ["## План и факт (наблюдаемые данные)",
             f"- План: {report['delivery']['planned']}; завершено: {report['delivery']['completed_planned']}; "
             f"перенос: {report['delivery']['carried']}; вне плана: {report['delivery']['unplanned']}",
             "## Хронология"]
    for row in report["events"]:
        text.append(f"- {row['at']} {safe(row['kind'])} {safe(row['item'])} ({links([row['id']])})")
    for kind, title in (("improvement", "Что получилось хорошо"), ("blocker", "Что мешало")):
        text.append("## " + title)
        for row in report["events"]:
            if row["kind"] == kind:
                text.append(f"- {safe(row['item'])}: {links([row['id']])}")
    text.append("## Темы обсуждения")
    for row in report["findings"]:
        text += [f"- {row['type']} / {row['confidence']}: {safe(row['statement'])} ({links(row['evidence'])})",
                 f"  Влияние: {safe(row['impact'])}. Вопрос: {safe(row['question'])}"]
        if row["alternatives"]:
            text.append("  Альтернативы: " + "; ".join(safe(x) for x in row["alternatives"]))
    text.append("## Наблюдаемые паттерны")
    for key, count in sorted(report["patterns"].items()):
        text.append(f"- {safe(key)}: {count}")
    text.append("## Action Items")
    for row in report["actions"]:
        text += [f"- [{row['status']}, {row['outcome']}] {safe(row['action'])}; ожидается: {safe(row['expected'])}",
                 "  " + "; ".join(f"{field}: {safe(row[field])}" for field in ("owner", "due", "criterion", "verification") if field in row)
                 + ("; " + links(row["evidence"]) if row["evidence"] else "")]
    text.append("## Результаты предыдущих договоренностей")
    text.append("Проверьте согласованные действия по истории и новым доказательствам; отсутствие данных не означает успех.")
    return "\n".join(text) + "\n"


def read_input():
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "Input too large")
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Repeated JSON field")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("analyze")
    commands.add_parser("plan")
    renderer = commands.add_parser("render")
    renderer.add_argument("--board", action="store_true")
    for action in ("history", "save", "feedback", "clear", "prioritize"):
        command = commands.add_parser(action)
        command.add_argument("--team", required=True)
        if action in ("save", "feedback", "clear"):
            command.add_argument("--yes", action="store_true")
        if action == "save":
            command.add_argument("--retain-days", type=int, default=90)
    args = parser.parse_args()
    try:
        if args.action == "plan":
            result = collection_plan(read_input())
        elif args.action in ("analyze", "render"):
            result = analyze(read_input())
            if args.action == "render":
                print(render(result, args.board), end="")
                return 0
        else:
            path = history_path(args.team)
            write = args.action in ("save", "feedback", "clear")
            require(not write or args.yes, "Local history changes require explicit consent")
            if args.action == "clear":
                # Clear rows only in this application's validated database. Never
                # remove arbitrary files or touch operating-system configuration.
                if path.is_file():
                    # Refuse unknown application files even if they happen to have
                    # the same filename; migrations are only for recognized history.
                    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as check:
                        require(check.execute("PRAGMA user_version").fetchone()[0] in (1, 2, 3, 4)
                                and check.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='retrospectives'").fetchone(),
                                "Not a retrospective history database")
                    with closing(connect(path, True)) as db:
                        with db:
                            db.execute("DELETE FROM retrospectives")
                            db.execute("DELETE FROM user_feedback")
                            db.execute("DELETE FROM hypothesis_feedback")
                        db.execute("VACUUM")
                result = {"enabled": False}
            elif args.action == "save":
                require(1 <= args.retain_days <= 365, "Retention must be 1..365 days")
                report = analyze(read_input())
                require(report["status"] != "BLOCKED", "Cannot save a blocked analysis")
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with closing(connect(path, True)) as db:
                    result = save(db, report, args.retain_days)
            elif not path.is_file():
                require(args.action in ("history", "prioritize"), "No local history")
                empty = {"enabled": False, "patterns": [], "feedback": [], "actions": [], "periods": []}
                result = prioritize(analyze(read_input()), empty) if args.action == "prioritize" else empty
            else:
                with closing(connect(path, write)) as db:
                    if args.action == "feedback":
                        result = feedback(db, read_input())
                    else:
                        if args.action == "prioritize":
                            report = analyze(read_input())
                            result = prioritize(report, history(db, before=report["period"]["start"]))
                        else:
                            result = history(db)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, OSError, sqlite3.Error, ZoneInfoNotFoundError) as error:
        # Never echo input strings, links, provider messages or stack traces.
        print(json.dumps({"status": "FAIL", "reason": type(error).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
