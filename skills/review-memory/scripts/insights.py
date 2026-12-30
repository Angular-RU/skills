"""Local conflict candidates and matched recurrence counts, without inference."""
import re


def norm(text):
    return " ".join(text.casefold().split()).rstrip(".!?")


def conflicts(db, domain=None, evidence_values=None):
    rows = db.execute("""SELECT id,domain,cue,lesson,evidence FROM lessons
                         WHERE state='active' AND (? IS NULL OR domain=?) ORDER BY id""", (domain, domain))
    groups = {}
    for number, area, cue, lesson, evidence in rows:
        if evidence_values is not None and evidence not in evidence_values:
            continue
        text = norm(lesson)
        negative = re.match(r"^(?:не|никогда не|запрещено|do not|don't|never|must not) +(.+)$", text)
        body = negative[1] if negative else re.sub(r"^(?:всегда|нужно|always|must) +", "", text)
        key = (area, norm(cue), body)
        groups.setdefault(key, ([], []))[int(bool(negative))].append(number)
    return [dict(positive=yes, negative=no) for yes, no in groups.values() if yes and no]


def observe(db, number, event, target, pair):
    if (not isinstance(pair, dict) or set(pair) != {"before", "after"}
            or any(not isinstance(v, list) for v in pair.values())):
        raise ValueError("Expected paired check vectors")
    a, b = pair["before"], pair["after"]
    if (not 0 <= target < len(a) == len(b) <= 64 or any(type(x) is not bool for x in a+b)):
        raise ValueError("Invalid recurrence target")
    db.execute("""CREATE TABLE IF NOT EXISTS recurrence(
        lesson_id INTEGER, event TEXT, target INTEGER, baseline INTEGER, assisted INTEGER,
        PRIMARY KEY(lesson_id,event),
        FOREIGN KEY(lesson_id,event) REFERENCES rule_use(lesson_id,event) ON DELETE CASCADE)""")
    expected = (target, int(not a[target]), int(not b[target]))
    db.execute("INSERT OR IGNORE INTO recurrence VALUES(?,?,?,?,?)", (number,event,*expected))
    saved = db.execute("SELECT target,baseline,assisted FROM recurrence WHERE lesson_id=? AND event=?",
                       (number,event)).fetchone()
    if tuple(saved) != expected:
        raise ValueError("Conflicting measurement for this application")


def rates(n, before, after):
    return dict(pairs=n, without_rule=before, with_rule=after,
                drop_pp=round(100*(before-after)/n, 2) if n else None,
                relative_drop_pct=round(100*(before-after)/before, 2) if before else None)


def counts(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recurrence'").fetchone():
        return {}
    return {number: rates(n, a, b) for number, n, a, b in db.execute(
        "SELECT lesson_id,count(*),sum(baseline),sum(assisted) FROM recurrence GROUP BY lesson_id")}


def combine(items):
    data = list(items)
    return rates(*(sum(row[field] for row in data) for field in ("pairs", "without_rule", "with_rule")))


def display(row):
    n = row["pairs"]
    if not n:
        return "Нет парных замеров"
    change = row["relative_drop_pct"]
    label = f"снижение {change}%" if change is not None and change >= 0 else (
        f"рост {-change}%" if change is not None else "нулевая база")
    return f'{row["without_rule"]}/{n} → {row["with_rule"]}/{n} · {label}'
