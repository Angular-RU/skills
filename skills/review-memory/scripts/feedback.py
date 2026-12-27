"""Poll a single explicitly configured repository with read-only gh/glab API calls."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn
import memory
import policy

# Untrusted text selects a public hypothesis. Never persist or forward the text.
RULES = {
    "role": (r"смен\w* рол|стар\w* рол|role change|stale response|sharereplay",
             "Check late responses and cached values when switching roles"),
    "detail": (r"детализац|drill.?down|состав выборк|расхожд\w* график",
               "Compare identities and effective filters across summary and detail"),
    "filter": (r"сброс\w* фильтр|примен\w* фильтр|apply filter|reset filter|черновик форм",
               "Distinguish draft edits, committed filters and reset behavior"),
    "binding": (r"привязк\w* (?:кноп|ссыл)|routerlink|navigatebyurl|template binding",
                "Exercise the actual binding and assert the resulting navigation"),
    "port": (r"интерфейс|абстракци|провайдер|redundant (?:port|interface)|public port",
             "Check callers, compatibility and behavior before adding another port"),
    "empty": (r"пуст\w* выборк|нет записей|empty (?:selection|source)|empty result",
              "Distinguish zero available records from an empty filtered view"),
    "cleanup": (r"finally|разблокир|taskcompletionsource|cleanup|освобод\w* операц",
                "Check that assertion failure still releases pending operations"),
    "cache": (r"к[еэ]ш|cache|ttl|validateonstart",
              "Check startup and first use with disabled cache and invalid options"),
    "coverage": (r"assert|что проверяет тест|какую ошибку|регресси|test coverage",
                 "Identify an observable defect the assertion must catch"),
}
TABLES = """
CREATE TABLE IF NOT EXISTS cursors(source TEXT PRIMARY KEY, since TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback(
 source TEXT, request INTEGER, topic TEXT, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
 PRIMARY KEY(source,request,topic));
"""


def stamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timezone")
    return parsed.astimezone(timezone.utc)


def utcnow():
    return datetime.now(timezone.utc)


class Source:
    def __init__(self, service, host, project, author):
        self.github = service == "github"
        self.host = host or ("github.com" if self.github else "gitlab.com")
        segments = project.split("/")
        if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", self.host)
                or len(segments) < 2 or (self.github and len(segments) != 2)
                or any(not re.fullmatch(r"[\w-][\w.-]*", s) for s in segments)
                or not re.fullmatch(r"[\w.-]+", author)):
            raise ValueError("Invalid source")
        self.author = author.casefold()
        self.key = hashlib.sha256(json.dumps(
            [service, self.host, project, self.author]).encode()).hexdigest()
        self.base = ("repos/" + project if self.github else "projects/" + quote(project, safe=""))

    def pages(self, endpoint):
        for page in range(1, 1001):
            sep = "&" if "?" in endpoint else "?"
            route = f"{self.base}/{endpoint}{sep}per_page=100&page={page}"
            result = subprocess.run(["gh" if self.github else "glab", "api", "--hostname",
                                     self.host, "--method", "GET", route], timeout=60,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
            rows = json.loads(result.stdout)
            if not isinstance(rows, list):
                raise ValueError("Expected paged response")
            yield from rows
            if len(rows) < 100:
                return
        raise ValueError("Page limit reached")

    def requests(self, since, until):
        endpoint = ("pulls?state=closed&sort=updated&direction=desc" if self.github else
                    "merge_requests?scope=all&order_by=updated_at&sort=desc")
        for item in self.pages(endpoint):
            if stamp(item["updated_at"]) < since:
                break
            if item["state"] not in ("merged", "closed"):
                continue
            ended = item.get("merged_at") or item.get("closed_at") or item["updated_at"]
            user = item["user"]["login"] if self.github else item["author"]["username"]
            if user.casefold() == self.author and since <= stamp(ended) <= until:
                yield int(item["number" if self.github else "iid"])

    def comments(self, number):
        if self.github:
            for endpoint in (f"issues/{number}/comments", f"pulls/{number}/comments",
                             f"pulls/{number}/reviews"):
                for note in self.pages(endpoint):
                    if note.get("state") in ("PENDING", "DISMISSED"):
                        continue
                    yield note
        else:
            for thread in self.pages(f"merge_requests/{number}/discussions"):
                yield from thread["notes"]

    def topics(self, number):
        topics = set()
        for note in self.comments(number):
            user = note.get("user" if self.github else "author") or {}
            name = (user.get("login" if self.github else "username") or "").casefold()
            if (not name or name == self.author or note.get("system") or user.get("bot")
                    or user.get("type") == "Bot" or name.endswith(("[bot]", "-bot", "_bot"))):
                continue
            body = (note.get("body") or "")[:16000].casefold()
            body = re.sub(r"```.*?```|^>.*?$", "", body, flags=re.S | re.M)
            topics.update(key for key, (pattern, _) in RULES.items() if re.search(pattern, body))
        return topics


def collect(db, source, start):
    with db:
        db.execute("INSERT OR IGNORE INTO cursors VALUES(?,?)", (source.key, start.isoformat()))
    row = db.execute("SELECT since FROM cursors WHERE source=?", (source.key,)).fetchone()
    since = stamp(row[0])
    until = utcnow()
    count = 0
    for number in source.requests(since, until):
        topics = source.topics(number)
        with db:
            for topic in sorted(topics):
                count += db.execute("INSERT OR IGNORE INTO feedback(source,request,topic) "
                                    "VALUES(?,?,?)", (source.key, number, topic)).rowcount
    # Overlap covers clock skew and delayed API visibility. Uniqueness prevents replay.
    checkpoint = max(since, until - timedelta(minutes=10)).isoformat()
    with db:
        db.execute("INSERT INTO cursors VALUES(?,?) ON CONFLICT(source) DO UPDATE "
                   "SET since=max(since,excluded.since)", (source.key, checkpoint))
    return count


def process(db, source, path, limit):
    completed = []
    pending = db.execute("SELECT request,topic FROM feedback WHERE source=? AND "
                         "status='pending' ORDER BY attempts,rowid LIMIT ?", (source.key, limit)).fetchall()
    for number, topic in pending:
        domain = next(d for d, group in learn.CASES.items() if topic in group)
        args = argparse.Namespace(action="run", domain=domain, topic=topic, candidate=None, rounds=None, default_rounds=1)
        with db:
            db.execute("UPDATE feedback SET attempts=attempts+1 WHERE source=? AND request=? AND topic=?",
                       (source.key, number, topic))
        result = learn.dispatch(db, args, path, hint=RULES[topic][1])
        if "results" not in result:
            raise ValueError("Training is off")
        status = result["results"][0]["status"]
        if status == "daily-limit":
            break
        if status not in policy.COMPLETED and status != "already-attempted":
            # A retry delay or another live experiment is not a completed review.
            continue
        with db:
            db.execute("UPDATE feedback SET status=? WHERE source=? AND request=? AND topic=?",
                       (status, source.key, number, topic))
        completed.append(dict(topic=topic, status=status))
    return completed


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=("github", "gitlab"))
    parser.add_argument("project")
    parser.add_argument("--author", required=True)
    parser.add_argument("--host")
    parser.add_argument("--since", type=stamp, help="first sync only, ISO UTC timestamp")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval", type=int, default=600)
    parser.add_argument("--limit", type=int, choices=range(1, 10), default=2)
    args = parser.parse_args()
    if args.interval < 60:
        parser.error("Use an interval of at least 60 seconds")
    start = args.since or utcnow()
    source = Source(args.service, args.host, args.project, args.author)
    path = memory.location()
    if path.is_symlink() or not path.is_file() or start > utcnow():
        parser.error("Check project memory and start time")
    import fcntl
    lock_path = path.with_suffix(f".{source.key}.sync")
    if lock_path.is_symlink():
        parser.error("Invalid lock path")
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A watcher is already running for this source")
        while True:
            if policy.effective_setting(path) is None:
                parser.error("Enable memory and a model first")
            try:
                with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.executescript(TABLES)
                    added = collect(db, source, start)
                    done = process(db, source, path, args.limit)
                    print(json.dumps(dict(queued=added, completed=done)), flush=True)
            except (OSError, sqlite3.Error, ImportError, ValueError, KeyError, TypeError,
                    AttributeError, http.client.HTTPException, subprocess.SubprocessError) as exc:
                print(f"Sync incomplete ({type(exc).__name__}). Check provider and API access.",
                      file=sys.stderr, flush=True)
                if not args.watch:
                    return 2
            if not args.watch:
                return 0
            time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
