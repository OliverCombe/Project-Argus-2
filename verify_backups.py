"""Verify completed ARGUS backup sets without loading production configuration."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from verify_integrity import inspect_db

FILES = ("argus.db", "argus_queue.db")
MANIFEST = "manifest.json"
SET = re.compile(r"set_[0-9]{8}_[0-9]{6}_[0-9]{6}_[a-f0-9]{12}")


def private(path, directory=False):
    info = path.lstat()
    valid = stat.S_ISDIR(info.st_mode) if directory else (
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    if (not valid or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)):
        raise ValueError("Unsafe file type, owner or permissions.")


def fingerprint(path):
    private(path)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return {"bytes": path.stat().st_size, "sha256": digest.hexdigest()}


def verify(folder):
    private(folder, True)
    actual_files = {
        p.name for p in folder.iterdir()
    }

    expected_files = {*FILES, MANIFEST}

    if actual_files != expected_files:

        raise ValueError(
            "Backup contents mismatch. "
            f"Missing: {expected_files - actual_files}. "
            f"Unexpected: {actual_files - expected_files}."
        )
    manifest = folder / MANIFEST
    private(manifest)
    if manifest.stat().st_size > 8192:
        raise ValueError("Oversized manifest.")
    data = json.loads(manifest.read_bytes())
    expected = {"version": 1, "set": folder.name,
                "files": {name: fingerprint(folder / name) for name in FILES}}
    if data != expected:
        raise ValueError("Manifest mismatch.")
    for name in FILES:
        if inspect_db(folder / name, queue=name == FILES[1]):
            raise ValueError("Database verification failed.")


def legacy_check(root, stamp):
    import shutil
    import sqlite3
    import tempfile
    from contextlib import closing

    pre_ontology = False

    with tempfile.TemporaryDirectory() as tmp:
        for prefix, filename in zip(("argus", "argus_queue"), FILES):
            source = root / f"{prefix}_{stamp}.db"
            private(source)
            for suffix, size in (("-wal", 0), ("-shm", 32768)):
                extra = root / (source.name + suffix)
                if extra.exists() or extra.is_symlink():
                    private(extra)
                    if extra.stat().st_size != size:
                        raise ValueError("Unexpected legacy sidecar size.")
            journal = root / (source.name + "-journal")
            if journal.exists() or journal.is_symlink():
                raise ValueError("Unresolved rollback journal.")
            destination = Path(tmp) / filename
            destination.touch(mode=0o600, exist_ok=False)
            shutil.copyfile(source, destination)
            # Only the disposable copy may leave WAL mode.
            with closing(sqlite3.connect(destination)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                    raise ValueError("Cannot normalize temporary copy.")
                if filename == FILES[0]:
                    pre_ontology = not db.execute(
                        "SELECT 1 FROM sqlite_master WHERE name IN "
                        "('ontology_objects', 'ontology_relationships')"
                    ).fetchone()
            issues = inspect_db(
                destination, queue=filename == FILES[1],
                pre_ontology=pre_ontology and filename == FILES[0],
            )
            if issues:
                raise ValueError("Invalid legacy database.")
    return "LEGACY_SCHEMA" if pre_ontology else "LEGACY_COMPATIBLE"


def audit(root):
    import sqlite3

    private(root, True)
    passed = failed = legacy = 0
    stamps = set()
    for item in root.iterdir():
        match = re.fullmatch(
            r"argus(?:_queue)?_([0-9]{8}_[0-9]{6}_[0-9]{6})[.]db(?:-wal|-shm)?",
            item.name,
        )
        if SET.fullmatch(item.name):
            try:
                verify(item)
                passed += 1
            except (OSError, ValueError, RecursionError):
                failed += 1
        elif match:
            stamps.add(match[1])
        else:
            failed += 1
    for stamp in sorted(stamps):
        try:
            print(legacy_check(root, stamp), stamp)
            legacy += 1
        except (OSError, ValueError, RecursionError, sqlite3.Error):
            print("REVIEW legacy group:", stamp)
            failed += 1
    return passed, failed, legacy


if __name__ == "__main__":
    try:
        good, bad, older = audit(Path(__file__).resolve().parent / "backups")
    except (OSError, ValueError):
        raise SystemExit("REVIEW: missing, inaccessible or unsafe backup directory.") from None
    print(f"Verified sets: {good}; review items: {bad}; legacy pairs passing integrity (no manifest): {older}")
    raise SystemExit(int(not good or bad > 0))
