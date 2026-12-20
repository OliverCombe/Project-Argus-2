import sqlite3

from contextlib import closing
from datetime import datetime, timezone

from config import BASE_DIR, DB_PATH, QUEUE_DB_PATH


def backup_databases():

    backup_dir = BASE_DIR / "backups"

    backup_dir.mkdir(
        mode=0o700,
        exist_ok=True
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    results = []

    for source_path in (
        DB_PATH,
        QUEUE_DB_PATH
    ):

        if not source_path.exists():

            raise FileNotFoundError(source_path)

        destination = backup_dir / (
            f"{source_path.stem}_{timestamp}.db"
        )

        destination.touch(mode=0o600, exist_ok=False)

        with closing(
            sqlite3.connect(source_path)
        ) as source:

            with closing(
                sqlite3.connect(destination)
            ) as target:

                source.backup(target)

                integrity = target.execute(
                    "PRAGMA integrity_check"
                ).fetchall()

                if integrity != [("ok",)]:

                    raise RuntimeError(
                        f"Backup integrity failure: {integrity}"
                    )

        results.append(str(destination))

    return results


if __name__ == "__main__":

    for path in backup_databases():

        print(f"Backup created: {path}")
