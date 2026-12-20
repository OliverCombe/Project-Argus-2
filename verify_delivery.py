"""Read-only snapshot of ARGUS's local delivery queue."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from config import QUEUE_DB_PATH

DELAY = timedelta(minutes=3)


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError
    return stamp.astimezone(timezone.utc)


def count(value):
    if type(value) is not int or value <= 0:
        raise ValueError
    return value


def inspect_queue(path, now=None):
    queued = pending = batches = 0
    oldest = None
    earliest = None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.execute("BEGIN")
        for hour, amount in db.execute("SELECT hour, message_count FROM queued_activity"):
            start = timestamp(hour)
            if start.minute or start.second or start.microsecond:
                raise ValueError
            queued += count(amount)
            earliest = min(earliest or start, start)

        for identity, created, raw in db.execute(
            "SELECT batch_id, created_at, payload FROM pending_batches"
        ):
            batch = json.loads(raw)
            stamp = timestamp(created)
            if batch["batch_id"] != identity or timestamp(batch["created_at"]) != stamp:
                raise ValueError
            events = batch["events"]
            if not isinstance(events, list) or not events:
                raise ValueError
            pending += sum(count(event["message_count"]) for event in events)
            batches += 1
            oldest = min(oldest or stamp, stamp)

    now = now or datetime.now(timezone.utc)
    if any(t and t > now for t in (earliest, oldest)):
        raise ValueError
    # Hour buckets give only a lower bound on how long activity has waited.
    lower = max(timedelta(), now - earliest - timedelta(hours=1)) if earliest else timedelta()
    age = now - oldest if oldest else timedelta()
    return queued, batches, pending, lower, age


def check(path):
    try:
        queued, batches, pending, lower, age = inspect_queue(path)
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        print("INCOMPLETE | Cannot read queue or invalid queue data")
        return 2
    print(f"Queued messages: {queued} | Pending batches: {batches} | Pending messages: {pending}")
    print(f"Oldest pending batch: {int(age.total_seconds())} s" if batches else "No pending batch")
    if queued:
        print(f"Oldest queued activity: at least {int(lower.total_seconds())} s")
    if age >= DELAY or lower >= DELAY:
        print("REVIEW | Delivery delayed by at least 3 minutes")
        return 1
    if queued or batches:
        print("INFO | Work outstanding. Recheck after the next flush.")
    else:
        print("PASS | Queue empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(check(QUEUE_DB_PATH))
