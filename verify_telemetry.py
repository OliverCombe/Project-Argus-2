"""Check locally queued payloads against the API models without sending requests."""
import sqlite3
from contextlib import closing

from pydantic import ValidationError

from api import ActivityBatch, ActivityBatchItem
from config import QUEUE_DB_PATH, is_authorized_guild


def check(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe or missing queue.")
    bad = pending = 0
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        for key, raw in db.execute("SELECT batch_id, payload FROM pending_batches"):
            try:
                batch = ActivityBatch.model_validate_json(raw)
                if str(batch.batch_id) != key or any(
                    not is_authorized_guild(event.guild_id) for event in batch.events
                ):
                    pending += 1
            except (ValidationError, TypeError):
                pending += 1
        for guild, channel, hour, count in db.execute(
            "SELECT guild_id,channel_id,hour,message_count FROM queued_activity"
        ):
            try:
                if type(count) is not int or count < 0 or not is_authorized_guild(guild):
                    bad += 1
                elif count:
                    ActivityBatchItem(
                        guild_id=guild, channel_id=channel, hour=hour,
                        message_count=min(count, 1_000_000),
                    )
            except ValidationError:
                bad += 1
    return bad, pending


if __name__ == "__main__":
    try:
        rows, batches = check(QUEUE_DB_PATH)
    except (OSError, ValueError, sqlite3.Error):
        raise SystemExit("INCOMPLETE: cannot inspect queue.") from None
    print(f"Incompatible queued rows: {rows}; incompatible pending batches: {batches}")
    raise SystemExit(int(bool(rows or batches)))
