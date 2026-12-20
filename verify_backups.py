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


def audit(root):
    private(root, True)
    passed = failed = legacy = 0
    for item in root.iterdir():
        if SET.fullmatch(item.name):
            try:
                verify(item)
                passed += 1
            except (OSError, ValueError, RecursionError):
                failed += 1
        elif re.fullmatch(r"argus(?:_queue)?_[0-9]{8}_[0-9]{6}_[0-9]{6}\.db", item.name):
            legacy += 1
        else:
            failed += 1
    return passed, failed, legacy


if __name__ == "__main__":
    try:
        good, bad, older = audit(Path(__file__).resolve().parent / "backups")
    except (OSError, ValueError):
        raise SystemExit("REVIEW: missing, inaccessible or unsafe backup directory.") from None
    print(f"Verified sets: {good}; review items: {bad}; unverified legacy files: {older}")
    raise SystemExit(int(not good or bad > 0))
