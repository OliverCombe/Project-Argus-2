"""Check live storage and the latest completed ARGUS backup."""
import argparse
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from security.storage import private_creation
from verify_backups import FILES, SET, private, verify
from verify_integrity import MAIN, QUEUE
from verify_storage_acceptance import acceptance

MIB = 1024**2
LABELS = ("PASS", "REVIEW", "INCOMPLETE")


def database(path, schema):
    private(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, fields in schema.items():
            if table not in tables:
                return 1, "required table missing"
            columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            if not set(fields.split()) <= columns:
                return 1, "required column missing"
    return 0, "schema readable"


def newest(folder, hours, now=None):
    private(folder, True)
    name = max((p.name for p in folder.iterdir() if SET.fullmatch(p.name)), default=None)
    if not name:
        return 1, "no completed backup set"
    stamp = datetime.strptime(name[4:26], "%Y%m%d_%H%M%S_%f").replace(tzinfo=timezone.utc)
    verify(folder / name)
    age = (now or datetime.now(timezone.utc)) - stamp
    if age < timedelta():
        return 1, "future backup timestamp"
    return int(age > timedelta(hours=hours)), f"verified, age {age.total_seconds()/3600:.2f} h, limit {hours} h"


def capacity(root, minimum):
    free = shutil.disk_usage(root).free
    return int(free < minimum * MIB), f"{free // MIB} MiB free, minimum {minimum} MiB"


def check(root, hours=24, minimum=1024, deep=False):
    stages = [
        ("Disk", capacity, (root, minimum)),
        (FILES[0], database, (root / FILES[0], MAIN)),
        (FILES[1], database, (root / FILES[1], QUEUE)),
        ("Newest backup", newest, (root / "backups", hours)),
    ]
    result = 0
    for label, probe, args in stages:
        try:
            code, detail = probe(*args)
        except FileNotFoundError:
            code, detail = 1, "required path missing"
        except ValueError:
            code, detail = 1, "file permissions, format or verification failed"
        except (OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
            code, detail = 2, type(exc).__name__
        print(f"{LABELS[code]} | {label} | {detail}")
        result = max(result, code)
    if deep:
        result = max(result, acceptance(root, hours))
    print("Storage health:", LABELS[result])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-age-hours", type=int, default=24)
    parser.add_argument("--min-free-mib", type=int, default=1024)
    parser.add_argument("--deep", action="store_true", help="Also run full storage acceptance")
    args = parser.parse_args()
    if not 1 <= args.max_age_hours <= 87600 or args.min_free_mib < 1:
        parser.error("Use 1–87600 hours and at least 1 MiB.")
    private_creation()
    return check(Path(__file__).resolve().parent, args.max_age_hours, args.min_free_mib, args.deep)


if __name__ == "__main__":
    raise SystemExit(main())
