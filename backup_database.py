import json
import secrets
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from config import BASE_DIR, DB_PATH, QUEUE_DB_PATH
from security.storage import private_creation
from verify_backups import FILES, MANIFEST, fingerprint, private, verify


def snapshot(source, destination):
    private(source)
    destination.touch(mode=0o600, exist_ok=False)
    deadline = time.monotonic() + 120

    def progress(_status, _remaining, _total):
        if time.monotonic() > deadline:
            raise TimeoutError("Backup exceeded the two-minute limit.")

    with closing(sqlite3.connect(source.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        with closing(sqlite3.connect(destination)) as copy:
            db.backup(copy, pages=256, progress=progress)
            # Keep a standalone database without WAL/SHM dependencies.
            if copy.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise RuntimeError("Could not finalize the backup.")


def backup_databases():
    root = BASE_DIR / "backups"
    root.mkdir(mode=0o700, exist_ok=True)
    private(root, True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    name = f"set_{stamp}_{secrets.token_hex(6)}"
    final = root / name
    stage = Path(tempfile.mkdtemp(prefix=".pending-", dir=root))
    try:
        folder = stage / name
        folder.mkdir(mode=0o700)
        # Keep SQLite working files outside the publishable directory.
        for source, filename in ((QUEUE_DB_PATH, FILES[1]), (DB_PATH, FILES[0])):
            temporary = stage / filename
            snapshot(source, temporary)
            private(temporary)
            for suffix in ("-wal", "-journal"):
                sidecar = stage / (filename + suffix)
                try:
                    size = sidecar.lstat().st_size
                except FileNotFoundError:
                    continue
                private(sidecar)
                if size:
                    raise RuntimeError("Unresolved transaction data in staged backup.")
            temporary.rename(folder / filename)
        data = {"version": 1, "set": name,
                "files": {file: fingerprint(folder / file) for file in FILES}}
        manifest = folder / MANIFEST
        manifest.touch(mode=0o600, exist_ok=False)
        manifest.write_text(json.dumps(data, indent=2), encoding="utf-8")
        verify(folder)
        folder.rename(final)
    finally:
        shutil.rmtree(stage)
    return [str(final / file) for file in FILES]


if __name__ == "__main__":
    private_creation()
    for path in backup_databases():
        print(f"Backup created: {path}")
