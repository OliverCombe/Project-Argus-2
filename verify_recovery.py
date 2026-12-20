"""Restore and exercise a verified pair exclusively in temporary storage."""
import argparse
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from security.storage import private_creation
from verify_backups import FILES, MANIFEST, SET, fingerprint, private, verify
from verify_integrity import inspect_db


def exercise(path, queue):
    marker = str(uuid4())
    if queue:
        query = "SELECT message_count FROM queued_activity WHERE channel_id=?"
        insert = """INSERT INTO queued_activity (guild_id, channel_id, hour, message_count)
                    VALUES ('1', ?, '2000-01-01T00:00:00+00:00', 1)"""
        delete = "DELETE FROM queued_activity WHERE channel_id=?"
    else:
        query = "SELECT 1 FROM processed_batches WHERE batch_id=?"
        insert = "INSERT INTO processed_batches (batch_id) VALUES (?)"
        delete = "DELETE FROM processed_batches WHERE batch_id=?"
    uri = path.as_uri() + "?mode=rw"

    def connect():
        db = sqlite3.connect(uri, uri=True, timeout=5)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    with closing(connect()) as db:
        if db.execute(query, (marker,)).fetchone():
            raise ValueError("Unexpected marker collision.")
        db.execute(insert, (marker,))
        db.rollback()
        if db.execute(query, (marker,)).fetchone():
            raise ValueError("Rollback failed.")
        db.execute(insert, (marker,))
        db.commit()
    with closing(connect()) as db:
        if db.execute(query, (marker,)).fetchall() != [(1,)]:
            raise ValueError("Committed marker missing after reopen.")
        db.execute(delete, (marker,))
        db.commit()
    with closing(connect()) as db:
        if db.execute(query, (marker,)).fetchone():
            raise ValueError("Marker removal failed.")
    if inspect_db(path, queue=queue):
        raise ValueError("Restored database failed integrity checks.")


def drill(root, selected=None):
    private(root, True)
    if selected is None:
        selected = max((p.name for p in root.iterdir() if SET.fullmatch(p.name)), default="")
    if not SET.fullmatch(selected):
        raise ValueError("No valid backup set selected.")
    source = root / selected
    private(source, True)
    if {p.name for p in source.iterdir()} != {*FILES, MANIFEST}:
        raise ValueError("Unexpected backup contents.")
    before = {name: fingerprint(source / name) for name in (*FILES, MANIFEST)}
    with tempfile.TemporaryDirectory(prefix="argus-drill-") as scratch:
        folder = Path(scratch).absolute() / selected
        folder.mkdir(mode=0o700)
        for name, expected in before.items():
            destination = folder / name
            fd = os.open(source / name, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as src:
                destination.touch(mode=0o600, exist_ok=False)
                with destination.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            if fingerprint(destination) != expected:
                raise ValueError("Copy mismatch.")
        verify(folder)
        for name in FILES:
            exercise(folder / name, name == FILES[1])
    for name, expected in before.items():
        if fingerprint(source / name) != expected:
            raise ValueError("Source changed during drill.")
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", dest="selected")
    args = parser.parse_args()
    private_creation()
    try:
        result = drill(Path(__file__).resolve().parent / "backups", args.selected)
    except (OSError, sqlite3.Error, ValueError, RecursionError) as error:
        reason = str(error) if type(error) is ValueError else type(error).__name__
        raise SystemExit(f"REVIEW recovery drill: {reason}") from None
    print("PASS recovery drill:", result)
    print("Both copies verified, exercised and removed. Source checksums unchanged.")
