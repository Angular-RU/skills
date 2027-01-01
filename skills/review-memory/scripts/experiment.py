"""Blinded paired evaluation. Only anonymous IDs and Boolean checks persist."""
import json
from math import comb
from secrets import randbelow

import policy


KINDS = ("synthetic", "measured")


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS quality_pairs(
        suite TEXT, event TEXT, assisted_first INTEGER NOT NULL,
        day TEXT, verdict TEXT, kind TEXT NOT NULL DEFAULT 'synthetic',
        PRIMARY KEY(suite,event))""")
    columns = {row[1] for row in db.execute("PRAGMA table_info(quality_pairs)")}
    if "kind" not in columns:
        db.execute("ALTER TABLE quality_pairs ADD COLUMN kind TEXT NOT NULL DEFAULT 'synthetic'")


def start(db, suite, event, kind="synthetic"):
    if kind not in KINDS:
        raise ValueError("Expected synthetic or measured pair")
    schema(db)
    db.execute("INSERT OR IGNORE INTO quality_pairs VALUES(?,?,?,NULL,NULL,?)",
               (suite, event, randbelow(2), kind))
    first, day = db.execute("SELECT assisted_first,day FROM quality_pairs WHERE suite=? AND event=?",
                            (suite, event)).fetchone()
    if day:
        raise ValueError("Pair already scored")
    return {"A": "memory" if first else "baseline", "B": "baseline" if first else "memory"}


def valid_vectors(a, b):
    return (isinstance(a, list) and isinstance(b, list) and 1 <= len(a) == len(b) <= 64
            and all(type(x) is bool for x in a + b))


def score(db, suite, event, pair):
    if (not isinstance(pair, dict) or set(pair) != {"A", "B"}
            or not valid_vectors(pair["A"], pair["B"])):
        raise ValueError("Expected matched A/B Boolean checks")
    row = db.execute("SELECT assisted_first,verdict FROM quality_pairs WHERE suite=? AND event=?",
                     (suite, event)).fetchone()
    if not row:
        raise ValueError("Unknown pair")
    a, b = pair["A"], pair["B"]
    verdict = json.dumps([b, a] if row[0] else [a, b])
    if row[1] is not None and row[1] != verdict:
        raise ValueError("Conflicting result")
    db.execute("""UPDATE quality_pairs SET day=?, verdict=?
                  WHERE suite=? AND event=? AND verdict IS NULL""", (policy.day(), verdict, suite, event))


def summarize(db, window):
    groups = {}
    by_kind = {}
    schema(db)
    for suite, verdict, kind in db.execute("""SELECT suite,verdict,kind FROM quality_pairs
            WHERE day>=? AND day<? ORDER BY suite""", window):
        if not isinstance(verdict, str) or not isinstance(suite, str) or kind not in KINDS:
            raise ValueError("Invalid stored pair")
        vectors = json.loads(verdict)
        if (not isinstance(vectors, list) or len(vectors) != 2 or not valid_vectors(*vectors)):
            raise ValueError("Invalid stored checks")
        before, after = map(all, vectors)
        targets = (groups.setdefault(suite, {}),
                   by_kind.setdefault(suite, {}).setdefault(kind, {}))
        for counts in targets:
            for key in ("pairs", "baseline", "assisted", "wins", "losses"):
                counts.setdefault(key, 0)
            counts["pairs"] += 1
            counts["baseline"] += before
            counts["assisted"] += after
            counts["wins"] += after and not before
            counts["losses"] += before and not after
    for counts in [*groups.values(), *(row for suite in by_kind.values() for row in suite.values())]:
        wins, losses = counts["wins"], counts["losses"]
        counts["delta_pp"] = round(100 * (wins - losses) / counts["pairs"], 2)
        # Exact two-sided McNemar test, conditional on discordant pairs.
        n = wins + losses
        if n:
            tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
            counts["p"] = min(1.0, 2 * tail / (1 << n))
        else:
            counts["p"] = None
    groups["by_kind"] = by_kind
    return groups
