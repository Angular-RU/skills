"""Private per-user defaults, project precedence and atomic training accounting."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile

DEFAULT_LIMIT = 48


def root():
    path = Path.home() / ".review-memory"
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError("Invalid memory directory")
    return path


def safe_file(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Invalid memory state file")
    return path


def defaults():
    path = safe_file(root() / "defaults.json")
    if not path.exists():
        return {"state": "unconfigured"}
    # Do not follow a symlink substituted between validation and open.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError("Defaults must be a private regular file (0600)")
        entry = json.load(file)
    if not isinstance(entry, dict):
        raise ValueError("Invalid global configuration")
    if entry.get("state") in ("off", "declined") and set(entry) == {"state"}:
        return entry
    if (set(entry) != {"state", "provider", "model", "rounds", "python", "cli", "daily_limit"}
            or entry["state"] != "enabled"
            or entry["provider"] not in ("claude", "custom", "ollama")
            or not isinstance(entry["model"], str)
            or type(entry["rounds"]) is not int or entry["rounds"] not in (1, 2)
            or not isinstance(entry["python"], str) or not Path(entry["python"]).is_absolute()
            or (entry["cli"] is not None if entry["provider"] == "ollama" else
                not isinstance(entry["cli"], str) or not Path(entry["cli"]).is_absolute())
            or type(entry["daily_limit"]) is not int or not 1 <= entry["daily_limit"] <= 1000):
        raise ValueError("Invalid global configuration")
    return entry


def save_defaults(entry):
    directory = root()
    directory.mkdir(mode=0o700, exist_ok=True)
    path = safe_file(directory / "defaults.json")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                     prefix=".defaults-", delete=False) as file:
        temp = Path(file.name)
        try:
            os.fchmod(file.fileno(), 0o600)
            json.dump(entry, file)
            file.flush()
            file.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def marker(path, suffix):
    return safe_file(path.with_suffix(suffix))


def mark(path, suffix):
    target = marker(path, suffix)
    if path.parent.is_symlink():
        raise ValueError("Invalid project directory")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with target.open("x"):
            pass
    except FileExistsError:
        safe_file(target)


def memory_enabled(path):
    entry = defaults()
    return (entry["state"] != "off" and not marker(path, ".disabled").exists()
            and (path.is_file() or entry["state"] == "enabled"))


def effective_setting(path):
    entry = defaults()
    if (entry["state"] == "off" or marker(path, ".disabled").exists()
            or marker(path, ".off").exists()):
        return None
    config = marker(path, ".model")
    if config.is_file():
        return config.read_text(encoding="utf-8")
    if entry["state"] == "enabled":
        return json.dumps({k: entry[k] for k in ("provider", "model", "rounds", "python", "cli")})
    return None


def day():
    return datetime.now(timezone.utc).date().isoformat()


def ledger_path():
    path = safe_file(root() / "training.sqlite3")
    for suffix in ("-journal", "-wal", "-shm"):
        safe_file(Path(str(path) + suffix))
    return path


def limit():
    return defaults().get("daily_limit", DEFAULT_LIMIT)


def remaining():
    cap = limit()
    path = ledger_path()
    if not path.exists():
        return cap
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily'").fetchone():
            return cap
        row = db.execute("SELECT calls FROM daily WHERE day=?", (day(),)).fetchone()
        return max(0, cap - (row[0] if row else 0))


def ledger():
    path = ledger_path()
    path.parent.mkdir(mode=0o700, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    except FileExistsError:
        safe_file(path)
    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA trusted_schema=OFF")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS daily(day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY, day TEXT NOT NULL);
    """)
    return db


def reserve_call():
    """Charge before invoking the provider, even if it times out or crashes."""
    with closing(ledger()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        cap = limit()
        today = day()
        db.execute("INSERT OR IGNORE INTO daily VALUES(?,0)", (today,))
        if not db.execute("UPDATE daily SET calls=calls+1 WHERE day=? AND calls<?",
                          (today, cap)).rowcount:
            raise ValueError("Daily training call limit reached")


def claim(domain, topic, lesson, entry, revision):
    """Claim once across checkouts; only a digest of local lesson text is stored."""
    key = hashlib.sha256(json.dumps([domain, topic, lesson, entry["provider"],
                                     entry["model"], revision], ensure_ascii=False).encode()).hexdigest()
    with closing(ledger()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        today = day()
        row = db.execute("SELECT calls FROM daily WHERE day=?", (today,)).fetchone()
        if (row[0] if row else 0) >= limit():
            return "daily-limit"
        return ("claimed" if db.execute("INSERT OR IGNORE INTO attempts VALUES(?,?)",
                                        (key, today)).rowcount else "already-attempted")
