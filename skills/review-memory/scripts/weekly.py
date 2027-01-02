"""Private weekly learning report and opt-in macOS scheduler."""
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import policy
import experiment
import weekly_view

LABEL = "org.angular-ru.review-memory"


def accepted(db, number):
    db.execute("""CREATE TABLE IF NOT EXISTS learned_on(
        id INTEGER PRIMARY KEY REFERENCES lessons(id) ON DELETE CASCADE, day TEXT NOT NULL)""")
    db.execute("INSERT OR IGNORE INTO learned_on VALUES(?,?)", (number, policy.day()))


def period(end=None):
    """Return the last seven completed UTC days as a half-open interval.

    ``end`` is injectable so callers and acceptance tests can verify the
    midnight boundary without depending on the host timezone. A datetime is
    converted to UTC before its date is selected; a date is already treated as
    a UTC calendar date.
    """
    if end is None:
        end = date.fromisoformat(policy.day())
    elif isinstance(end, datetime):
        if end.tzinfo is None:
            raise ValueError("Expected a timezone-aware datetime")
        end = end.astimezone(timezone.utc).date()
    elif not isinstance(end, date):
        raise TypeError("Expected a date or timezone-aware datetime")
    return (end - timedelta(days=7)).isoformat(), end.isoformat()


def summary(db, window):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    runs = {}
    rules = []
    daily = {}
    lesson_columns = {r[1] for r in db.execute("PRAGMA table_info(lessons)")}
    if "training_days" in tables:
        for day, status, count in db.execute("""SELECT day,status,runs FROM training_days
                WHERE day>=? AND day<?""", window):
            if type(count) is not int or count < 0:
                raise ValueError("Invalid run count")
            daily.setdefault(day, {})[status] = count
            runs[status] = runs.get(status, 0) + count
    if "learned_on" in tables:
        source_filter = " AND source='model'" if "source" in lesson_columns else ""
        query = ("""SELECT day,id,domain,lesson
                FROM learned_on JOIN lessons USING(id) WHERE day>=? AND day<?
                AND state='active'""" + source_filter + " ORDER BY day,id")
        for day, number, domain, lesson in db.execute(query, window):
            item = dict(day=day, id=number, domain=domain)
            if domain in ("angular", "engineering", "csharp"):
                item["lesson"] = lesson
            rules.append(item)
    ab = experiment.summarize(db, window) if "quality_pairs" in tables else {}
    return dict(runs=runs, active_rules=rules, daily=daily, ab=ab)


def publish(window, projects):
    root = policy.root()
    root.mkdir(mode=0o700, exist_ok=True)
    report = dict(start_utc=window[0], end_exclusive_utc=window[1], projects=projects)
    for name, content in (("weekly-latest.json", json.dumps(report, ensure_ascii=False, indent=2)),
                          ("weekly-latest.html", weekly_view.render(window, projects))):
        target = policy.safe_file(root / name)
        with tempfile.NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as out:
            temp = Path(out.name)
            try:
                out.write(content)
                out.close()
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)


def schedule(content, remove=False):
    if sys.platform != "darwin":
        raise ValueError("Weekly LaunchAgent requires macOS")
    from maintenance import launch_agent
    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise ValueError("Run weekly setup as the signed-in user without elevated privileges")
    if content != launch_agent():
        raise ValueError("Expected the bundled weekly maintenance command")
    library = Path.home() / "Library"
    folder = library / "LaunchAgents"
    for directory in (library, folder):
        if directory.is_symlink() or (directory.exists() and (
                not directory.is_dir() or directory.stat().st_uid != os.getuid()
                or directory.stat().st_mode & 0o022)):
            raise ValueError("Unsafe LaunchAgents directory")
    path = policy.safe_file(folder / (LABEL + ".plist"))
    domain = f"gui/{os.getuid()}"

    def launch(*args):
        try:
            return subprocess.run(["/bin/launchctl", *args], timeout=15,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired as error:
            raise ValueError("launchctl timed out. Check registration before retrying") from error

    existing = path.exists()
    if existing and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o022
                     or path.read_bytes() != content):
        raise ValueError("Different LaunchAgent exists. Use the original installation to remove it")
    loaded = launch("print", domain + "/" + LABEL) == 0
    if loaded and not existing:
        raise ValueError("LaunchAgent label already in use")
    if remove:
        if loaded and launch("bootout", domain, str(path)):
            raise ValueError("Cannot unload LaunchAgent")
        path.unlink(missing_ok=True)
        return "removed"
    if loaded:
        return "installed"
    if not existing:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(content)
    if launch("bootstrap", domain, str(path)):
        if not existing:
            path.unlink()
        raise ValueError("Cannot bootstrap LaunchAgent")
    if launch("print", domain + "/" + LABEL):
        raise ValueError("Cannot verify LaunchAgent")
    return "installed"
