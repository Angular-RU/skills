"""Project-local Harness² counters. Never store prompts, lessons or raw responses here."""
import sqlite3
import policy
from contextlib import closing

OUTCOMES = ("active", "no-gain", "rejected", "already-reviewed", "incomplete")
FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


class Usage:
    def __init__(self):
        self.calls = self.measured = 0
        self.counts = dict.fromkeys(FIELDS, 0)

    def add(self, data):
        self.calls += 1
        if not isinstance(data, dict):
            return
        values = [data.get(key, 0 if key.startswith("cache_") else None) for key in FIELDS]
        if any(type(n) is not int or not 0 <= n <= 10**12 for n in values):
            return
        self.measured += 1
        for key, n in zip(FIELDS, values):
            self.counts[key] += n

    def report(self):
        known = sum(self.counts.values()) if self.measured else None
        return dict(calls=self.calls, measured_calls=self.measured,
                    known_tokens=known, total_tokens=known if self.calls == self.measured else None,
                    **{k: v if self.measured else None for k, v in self.counts.items()})


def record(db, domain, topic, outcome, usage):
    status = outcome if outcome in OUTCOMES else "incomplete"
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS training_days(
            day TEXT, status TEXT, runs INTEGER, PRIMARY KEY(day,status))""")
        db.execute("""INSERT INTO training_days VALUES(?,?,1)
            ON CONFLICT(day,status) DO UPDATE SET runs=runs+1""", (policy.day(), status))
        db.execute("""CREATE TABLE IF NOT EXISTS training_metrics(
            domain TEXT, topic TEXT, status TEXT, runs INTEGER, calls INTEGER,
            measured INTEGER, tokens INTEGER, PRIMARY KEY(domain,topic,status))""")
        db.execute("""INSERT INTO training_metrics VALUES(?,?,?,1,?,?,?)
            ON CONFLICT(domain,topic,status) DO UPDATE SET runs=runs+1,
            calls=calls+excluded.calls, measured=measured+excluded.measured,
            tokens=tokens+excluded.tokens""",
                   (domain, topic, status, usage.calls, usage.measured, sum(usage.counts.values())))


def summary(db=None):
    counts = dict.fromkeys(OUTCOMES, 0)
    calls = measured = tokens = 0
    if db is not None and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='training_metrics'").fetchone():
        for status, runs, attempted, covered, known in db.execute(
                "SELECT status,runs,calls,measured,tokens FROM training_metrics"):
            counts[status] += runs
            calls += attempted
            measured += covered
            tokens += known
    completed = sum(counts.values()) - counts["incomplete"]
    return dict(outcomes=counts, completed=completed,
                acceptance_pct=round(100 * counts["active"] / completed, 2) if completed else None,
                calls=calls, measured_calls=measured, known_tokens=tokens if measured else None,
                total_tokens=tokens if measured and calls == measured else None)


def read(path):
    if path.is_symlink():
        raise ValueError("Refusing symlinked storage")
    if not path.is_file():
        return summary()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return summary(db)
