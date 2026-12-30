"""Blinded paired evaluation. Only anonymous IDs and Boolean checks persist."""
import json
from math import comb
from secrets import randbelow

import policy


def start(db, suite, event):
    db.execute("""CREATE TABLE IF NOT EXISTS quality_pairs(
        suite TEXT, event TEXT, assisted_first INTEGER NOT NULL,
        day TEXT, verdict TEXT, PRIMARY KEY(suite,event))""")
    db.execute("INSERT OR IGNORE INTO quality_pairs VALUES(?,?,?,NULL,NULL)",
               (suite, event, randbelow(2)))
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
    for suite, verdict in db.execute("""SELECT suite,verdict FROM quality_pairs
            WHERE day>=? AND day<? ORDER BY suite""", window):
        if not isinstance(verdict, str) or not isinstance(suite, str):
            raise ValueError("Invalid stored pair")
        vectors = json.loads(verdict)
        if (not isinstance(vectors, list) or len(vectors) != 2 or not valid_vectors(*vectors)):
            raise ValueError("Invalid stored checks")
        before, after = map(all, vectors)
        counts = groups.setdefault(suite, dict(pairs=0, baseline=0, assisted=0, wins=0, losses=0))
        counts["pairs"] += 1
        counts["baseline"] += before
        counts["assisted"] += after
        counts["wins"] += after and not before
        counts["losses"] += before and not after
    for counts in groups.values():
        wins, losses = counts["wins"], counts["losses"]
        counts["delta_pp"] = round(100 * (wins - losses) / counts["pairs"], 2)
        # Exact two-sided McNemar test, conditional on discordant pairs.
        n = wins + losses
        if n:
            tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
            counts["p"] = min(1.0, 2 * tail / (1 << n))
        else:
            counts["p"] = None
    return groups
