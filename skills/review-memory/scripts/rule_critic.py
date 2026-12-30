"""Blind comparison of paired boolean checks. No local rule or task text leaves the checkout."""
import json
import secrets

import learn
import policy

THRESHOLD = 3


def schema(db):
    if "critic" not in {row[1] for row in db.execute("PRAGMA table_info(rule_use)")}:
        db.execute("ALTER TABLE rule_use ADD COLUMN critic TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS rule_pause(
        lesson_id INTEGER PRIMARY KEY REFERENCES lessons(id) ON DELETE CASCADE,
        boundary INTEGER DEFAULT 0)""")


def reconcile(db, number):
    if "source" not in {row[1] for row in db.execute("PRAGMA table_info(lessons)")}:
        return
    if not db.execute("SELECT 1 FROM lessons WHERE id=? AND source='model' AND state='active'",
                      (number,)).fetchone():
        return
    votes = db.execute("""SELECT coalesce(rating,critic) FROM rule_use
        WHERE lesson_id=? AND rowid>coalesce((SELECT boundary FROM rule_pause WHERE lesson_id=?),0)
        ORDER BY rowid DESC LIMIT ?""", (number, number, THRESHOLD)).fetchall()
    if len(votes) == THRESHOLD and all(row[0] == "harmful" for row in votes):
        db.execute("UPDATE lessons SET state='paused' WHERE id=?", (number,))


def restore(db, number):
    if not db.execute("UPDATE lessons SET state='active' WHERE id=? AND state='paused' AND source='model'",
                      (number,)).rowcount:
        raise ValueError("Expected automatically paused rule")
    db.execute("""INSERT OR REPLACE INTO rule_pause(lesson_id,boundary)
                  SELECT ?,coalesce(max(rowid),0) FROM rule_use WHERE lesson_id=?""", (number, number))


def judge(pair, model):
    if not isinstance(pair, dict) or set(pair) != {"before", "after"}:
        raise ValueError("Expected matched check results")
    a, b = pair["before"], pair["after"]
    if (not isinstance(a, list) or not isinstance(b, list) or not 1 <= len(a) == len(b) <= 64
            or any(type(x) is not bool for x in a + b)):
        raise ValueError("Use equal non-empty boolean vectors")
    gain = any(y and not x for x, y in zip(a, b))
    loss = any(x and not y for x, y in zip(a, b))
    if gain and loss:
        return "uncertain"
    flip = secrets.randbits(1)
    policy.reserve_call()
    answer = model('Compare matched tests. True means passed. Choose the side that passes a strict '
                   'superset of checks, equal for identical checks, otherwise uncertain. '
                   'Return JSON {"winner":"A|B|equal|uncertain"}.',
                   {"A": b if flip else a, "B": a if flip else b})
    expected = ("A" if flip == gain else "B") if gain or loss else "equal"
    if answer != {"winner": expected}:
        return "uncertain"
    return "helpful" if gain else "harmful" if loss else "neutral"


def assess(db, path, number, event, raw):
    setting = policy.effective_setting(path)
    if setting is None:
        return "disabled"
    with policy.topic_guard("engineering", "rule-critic") as acquired:
        if not acquired:
            return "busy"
        key = (number, event)
        row = db.execute("SELECT critic,rating FROM rule_use WHERE lesson_id=? AND event=?", key).fetchone()
        if not row or row[1] is not None:
            return "skipped"
        if row[0] is not None:
            return row[0]
        verdict = judge(json.loads(raw), learn.provider_for(setting))
        with db:
            db.execute("BEGIN IMMEDIATE")
            if policy.effective_setting(path) != setting:
                return "disabled"
            if not db.execute("""UPDATE rule_use SET critic=? WHERE lesson_id=? AND event=?
                                 AND rating IS NULL AND critic IS NULL""", (verdict, *key)).rowcount:
                return "skipped"
            reconcile(db, number)
        return verdict
