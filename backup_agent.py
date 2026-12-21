"""Schedule verified ARGUS backup pairs. Pruning requires explicit opt-in."""

import argparse
import fcntl
import os
import plistlib
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from monitor_incidents import private_fd
from security.storage import private_creation
from verify_backups import FILES, MANIFEST, SET, private, verify

ROOT = Path(__file__).resolve().parent
LABEL = "com.argus.backup"
PLIST = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
INTERVAL = timedelta(hours=12)
RETENTION = timedelta(days=14)
MIN_SETS = 7


def prepare(prune):
    args = [sys.executable, str(ROOT / "backup_agent.py"), "run"]
    if prune:
        args.append("--prune")
    data = plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": args,
            "WorkingDirectory": str(ROOT),
            "StartInterval": 3600,
            "RunAtLoad": True,
            "Umask": 0o077,
        }
    )
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    if PLIST.is_symlink():
        raise PermissionError
    if PLIST.exists():
        if PLIST.read_bytes() != data:
            raise FileExistsError("Different configuration already exists")
    else:
        with PLIST.open("xb") as stream:
            stream.write(data)
    print("Prepared", PLIST, "| pruning enabled:", prune)


def timestamp(path):
    return datetime.strptime(path.name[4:26], "%Y%m%d_%H%M%S_%f").replace(
        tzinfo=timezone.utc
    )


def inventory(root):
    private(root, True)
    return sorted((p for p in root.iterdir() if SET.fullmatch(p.name)), reverse=True)


def candidates(sets, now):
    return [p for p in sets[MIN_SETS:] if now - timestamp(p) > RETENTION]


def cycle(root, now, preview, prune):
    sets = inventory(root)
    if sets and timestamp(sets[0]) > now:
        raise ValueError("Future backup timestamp")
    due = not sets or now - timestamp(sets[0]) >= INTERVAL
    if not preview and not due:
        verify(sets[0])
        print("PASS | Latest backup verified. No backup due.")
        return
    if not preview:
        from backup_database import backup_databases

        size = sum(
            p.stat().st_size
            for name in FILES
            for p in (root.parent / name, root.parent / (name + "-wal"))
            if p.exists()
        )
        if shutil.disk_usage(root).free < 1024**3 + 2 * size:
            raise OSError("Insufficient space")
        created = Path(backup_databases()[0]).parent
        sets = inventory(root)
        if not sets or sets[0] != created:
            raise ValueError("Concurrent or unexpected backup")
        verify(created)
        print("PASS | Created and verified", created.name)
    expired = candidates(sets, now)
    if preview or (expired and prune):
        for folder in sets:
            verify(folder)
    print(f"Completed sets: {len(sets)} | Eligible for pruning: {len(expired)}")
    for folder in expired:
        if preview or not prune:
            print("WOULD REMOVE", folder.name)
            continue
        # Never walk or recursively delete a directory.
        verify(folder)
        for name in (*FILES, MANIFEST):
            (folder / name).unlink()
        folder.rmdir()
        print("Removed", folder.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "preview", "run"])
    parser.add_argument("--prune", action="store_true")
    args = parser.parse_args()
    private_creation()
    try:
        if args.action == "prepare":
            prepare(args.prune)
            return 0
        root = ROOT / "backups"
        if args.action == "run":
            root.mkdir(mode=0o700, exist_ok=True)
        state = Path.home() / "Library" / "Application Support" / "ARGUS" / "backup"
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        private(state, True)
        fd = private_fd(state / "backup.lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            cycle(
                root, datetime.now(timezone.utc), args.action == "preview", args.prune
            )
        finally:
            os.close(fd)
        return 0
    except BlockingIOError:
        print("REVIEW | Backup job already running.")
    except FileExistsError:
        print("REVIEW | Existing configuration differs. No replacement made.")
    except (OSError, ValueError, RuntimeError, sqlite3.Error, OverflowError) as error:
        print("REVIEW | Backup job failed:", type(error).__name__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
