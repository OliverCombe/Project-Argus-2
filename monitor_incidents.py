"""Run local ARGUS monitors once or list recent incidents. macOS/POSIX."""
import argparse
import fcntl
import os
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from security.storage import private_creation

ROOT = Path(__file__).resolve().parent
STATE = Path.home() / "Library" / "Application Support" / "ARGUS" / "incidents"
CHECKS = {
    "runtime": ("verify_runtime.py", 30),
    "delivery": ("verify_delivery.py", 30),
    "storage": ("verify_storage_health.py", 180),
}


def probe(name):
    script, limit = CHECKS[name]
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / script)], cwd=ROOT,
            capture_output=True, timeout=limit, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "INCOMPLETE"
    lines = result.stdout.splitlines()
    if result.returncode == 1 and any(line.startswith(b"REVIEW |") for line in lines):
        return "REVIEW"
    if result.returncode != 0:
        return "INCOMPLETE"
    if name == "delivery" and any(line.startswith(b"INFO |") for line in lines):
        return "BUSY"
    if name == "storage":
        return "PASS" if lines[-1:] == [b"Storage health: PASS"] else "INCOMPLETE"
    if name == "delivery":
        return "PASS" if b"PASS | Queue empty" in lines else "INCOMPLETE"
    if len(lines) >= 4 and all(line.startswith(b"PASS |") for line in lines):
        return "PASS"
    return "INCOMPLETE"


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY,
            monitor TEXT NOT NULL,
            opened TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            observations INTEGER NOT NULL,
            last_status TEXT NOT NULL,
            resolved TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS active_monitor
            ON incidents(monitor) WHERE resolved IS NULL;
    """)


def record(db, name, status, stamp):
    row = db.execute(
        "SELECT id FROM incidents WHERE monitor=? AND resolved IS NULL", (name,)
    ).fetchone()
    if status == "BUSY":
        return ("HELD", row[0]) if row else ("BUSY", None)
    if status == "PASS":
        if not row:
            return "HEALTHY", None
        db.execute("UPDATE incidents SET resolved=? WHERE id=?", (stamp, row[0]))
        return "RESOLVED", row[0]
    if status not in ("INCOMPLETE", "REVIEW"):
        raise ValueError
    if row:
        db.execute("""
            UPDATE incidents SET last_seen=?, observations=observations+1,
            last_status=? WHERE id=?
        """, (stamp, status, row[0]))
        return "ONGOING", row[0]
    cursor = db.execute("""
        INSERT INTO incidents(monitor, opened, last_seen, observations, last_status)
        VALUES (?, ?, ?, 1, ?)
    """, (name, stamp, stamp, status))
    return "OPENED", cursor.lastrowid


def run(db, history):
    if history:
        rows = db.execute("""
            SELECT id, monitor, opened, last_seen, observations, last_status, resolved
            FROM incidents ORDER BY resolved IS NULL DESC, id DESC LIMIT 30
        """).fetchall()
        for key, name, start, last, count, status, end in rows:
            print(f"#{key} {name} | opened {start} | last issue {last} ({status}) "
                  f"| observations {count} | resolved {end or 'OPEN'}")
        if not rows:
            print("No recorded incidents.")
        return 0
    code = 0
    for name in CHECKS:
        status = probe(name)
        with db:
            action, key = record(db, name, status, datetime.now(timezone.utc).isoformat())
        print(f"{name} | {status} | {action}" + (f" #{key}" if key else ""))
        if status == "INCOMPLETE":
            code = 2
        elif action in ("HELD", "OPENED", "ONGOING"):
            code = max(code, 1)
    return code


def private_fd(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600):
            raise PermissionError
        return fd
    except BaseException:
        os.close(fd)
        raise


def monitor(folder, history=False):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError
    path = folder / "incidents.db"
    fd = private_fd(folder / "monitor.lock")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Close the validation descriptor before SQLite acquires its own locks.
        os.close(private_fd(path))
        with closing(sqlite3.connect(path)) as db:
            initialize(db)
            return run(db, history)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    private_creation()
    try:
        return monitor(STATE, args.history)
    except BlockingIOError:
        print("INCOMPLETE | Another monitor is running")
    except (OSError, sqlite3.Error, ValueError) as exc:
        print("INCOMPLETE | Incident storage |", type(exc).__name__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
