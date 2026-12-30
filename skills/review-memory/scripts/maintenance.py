"""Offline maintenance for enabled checkout databases. No provider calls."""
import argparse
from contextlib import closing
from datetime import date
import json
import os
import plistlib
from pathlib import Path
import re
import sqlite3
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge
import policy
import weekly as digest


def exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def trust(db):
    """One vote per application. Manual feedback supersedes the critic."""
    fields = {r[1] for r in db.execute("PRAGMA table_info(rule_use)")}
    if not fields:
        return {}
    critic = "critic" if "critic" in fields else "NULL"
    votes = {}
    for number, manual, automatic in db.execute("SELECT lesson_id,rating," + critic + " FROM rule_use"):
        verdict = manual or automatic
        if verdict not in ("helpful", "neutral", "harmful"):
            continue
        weight = 1 if manual else 0.5
        row = votes.setdefault(number, [0, 0, 0])
        row[0] += weight * {"helpful": 1, "neutral": 0.5, "harmful": 0}[verdict]
        row[1] += weight
        row[2] += 1
    return {k: {"score": round(100 * (1 + good) / (2 + weight), 1), "votes": n}
            for k, (good, weight, n) in votes.items()}


def aliases(db):
    if not exists(db, "duplicate_rules"):
        return {}
    return dict(db.execute("""SELECT d.member,d.primary_id FROM duplicate_rules d
        JOIN lessons a ON a.id=d.member JOIN lessons b ON b.id=d.primary_id
        WHERE a.state='active' AND b.state='active' AND a.source='model' AND b.source='model'
        AND a.domain=b.domain AND a.cue=b.cue"""))


def signature(text):
    # Only collapse a trailing sentence period after prose. Preserve case, operators and code.
    value = text.strip()
    if re.fullmatch(r"[a-zA-Zа-яА-Я ]+\.", value) and " " in value:
        return value[:-1]
    return value


def weekly(db, force=False):
    """Caller holds the write transaction; failed runs roll back with their marker."""
    today = policy.day()
    if exists(db, "maintenance_run"):
        last = db.execute("SELECT day FROM maintenance_run WHERE id=1").fetchone()
        if last and not force and 0 <= (date.fromisoformat(today) - date.fromisoformat(last[0])).days < 7:
            return {"status": "not-due", "last": last[0]}
    if "source" not in {r[1] for r in db.execute("PRAGMA table_info(lessons)")}:
        return {"status": "legacy"}
    archived = knowledge.sweep(db)
    db.execute("CREATE TABLE IF NOT EXISTS maintenance_run(id INTEGER PRIMARY KEY, day TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS duplicate_rules(
        member INTEGER PRIMARY KEY REFERENCES lessons(id) ON DELETE CASCADE,
        primary_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE)""")
    db.execute("DELETE FROM duplicate_rules")
    excluded = {row[0] for row in db.execute("SELECT id FROM separate_rules")} if exists(db, "separate_rules") else set()
    groups = {}
    for number, domain, cue, lesson in db.execute("""SELECT id,domain,cue,lesson FROM lessons
            WHERE state='active' AND source='model' AND domain IN ('angular','csharp','engineering')
            ORDER BY id"""):
        if number in excluded:
            continue
        groups.setdefault((domain, cue, signature(lesson)), []).append(number)
    scores = trust(db)
    links = []
    for ids in groups.values():
        if len(ids) > 1:
            primary = max(ids, key=lambda i: (scores.get(i, {}).get("score", 50), -i))
            links.extend((i, primary) for i in ids if i != primary)
    db.executemany("INSERT INTO duplicate_rules VALUES(?,?)", links)
    db.execute("INSERT OR REPLACE INTO maintenance_run VALUES(1,?)", (today,))
    return dict(status="done", day=today, archived=archived, duplicates=len(links))


def run_all(window=None):
    projects = []
    root = policy.root()
    results = []
    for folder in sorted(root.iterdir()) if root.exists() else []:
        if not re.fullmatch("[0-9a-f]{64}", folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        path = folder / "memory.sqlite3"
        try:
            if path.is_symlink() or not path.is_file() or not policy.memory_enabled(path):
                continue
            with closing(sqlite3.connect(path.as_uri()+"?mode=rw", uri=True, timeout=2)) as db, db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                result = weekly(db)
                if window:
                    details = digest.summary(db, window)
        except (sqlite3.Error, OSError, ValueError):
            result = {"status": "incomplete"}
            details = {}
        results.append(dict(project=folder.name[:12], **result))
        if window:
            projects.append(dict(project=folder.name[:12], status=result["status"], **details))
    if window:
        digest.publish(window, projects)
    return results


def separate(db, number):
    if number not in aliases(db):
        raise ValueError("Expected a merged rule ID")
    db.execute("CREATE TABLE IF NOT EXISTS separate_rules(id INTEGER PRIMARY KEY REFERENCES lessons ON DELETE CASCADE)")
    db.execute("INSERT OR IGNORE INTO separate_rules VALUES(?)", (number,))
    db.execute("DELETE FROM duplicate_rules WHERE member=?", (number,))


def launch_agent():
    return plistlib.dumps({
        "Label": digest.LABEL,
        "ProgramArguments": [sys.executable, "-I", str(Path(__file__).resolve()), "--all-enabled"],
        "StartCalendarInterval": {"Weekday": 1, "Hour": 10, "Minute": 0},
    })


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all-enabled", action="store_true")
    mode.add_argument("--launch-agent", action="store_true")
    mode.add_argument("--install-weekly", action="store_true")
    mode.add_argument("--remove-weekly", action="store_true")
    mode.add_argument("--separate", type=int)
    args = parser.parse_args()
    if args.launch_agent:
        sys.stdout.buffer.write(launch_agent())
    elif args.install_weekly or args.remove_weekly:
        try:
            print(json.dumps({"weekly": digest.schedule(launch_agent(), args.remove_weekly)}))
        except (ValueError, OSError, TimeoutError) as error:
            parser.error(str(error))
    elif args.separate is not None:
        import memory
        path = policy.safe_file(memory.location())
        if not path.is_file() or not policy.memory_enabled(path):
            parser.error("Memory disabled")
        with closing(sqlite3.connect(path.as_uri()+"?mode=rw", uri=True)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            separate(db, args.separate)
        print(json.dumps({"separated": args.separate}))
    else:
        reports = run_all(digest.period())
        print(json.dumps(reports))
        sys.exit(2 if any(r["status"] == "incomplete" for r in reports) else 0)
