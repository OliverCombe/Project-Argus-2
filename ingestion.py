import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx

from api_client import post
from config import MAX_BATCH_AGE_DAYS, QUEUE_DB_PATH


class ActivityBuffer:

    def __init__(self):

        self.db_path = QUEUE_DB_PATH
        self.flush_lock = asyncio.Lock()

        self.initialize_database()

    def connect(self):

        db = sqlite3.connect(
            self.db_path,
            timeout=10
        )

        db.execute("PRAGMA synchronous = FULL")

        return db

    def initialize_database(self):

        with self.connect() as db:

            db.execute("PRAGMA journal_mode = WAL")

            db.execute("""
                CREATE TABLE IF NOT EXISTS queued_activity (
                    guild_id TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    hour TEXT NOT NULL,
                    message_count INTEGER NOT NULL DEFAULT 0,

                    PRIMARY KEY (
                        guild_id,
                        channel_id,
                        hour
                    )
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS pending_batches (
                    batch_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

    def record(self, guild_id, channel_id):

        hour = datetime.now(timezone.utc).replace(
            minute=0,
            second=0,
            microsecond=0
        ).isoformat()

        with self.connect() as db:

            db.execute("""
                INSERT INTO queued_activity (
                    guild_id,
                    channel_id,
                    hour,
                    message_count
                )

                VALUES (?, ?, ?, 1)

                ON CONFLICT (
                    guild_id,
                    channel_id,
                    hour
                )

                DO UPDATE SET message_count =
                    message_count + 1
            """, (
                str(guild_id),
                str(channel_id),
                hour
            ))

    def prepare_batch(self):

        with self.connect() as db:

            db.execute("BEGIN IMMEDIATE")

            existing = db.execute("""
                SELECT payload
                FROM pending_batches
                ORDER BY created_at ASC
                LIMIT 1
            """).fetchone()

            if existing:

                return json.loads(existing[0])

            records = db.execute("""
                SELECT
                    guild_id,
                    channel_id,
                    hour,
                    message_count

                FROM queued_activity

                WHERE message_count > 0

                ORDER BY hour ASC

                LIMIT 5000
            """).fetchall()

            if not records:

                return None

            events = []

            for guild_id, channel_id, hour, count in records:

                submitted_count = min(
                    count,
                    1_000_000
                )

                events.append({
                    "guild_id": guild_id,
                    "channel_id": channel_id,
                    "hour": hour,
                    "message_count": submitted_count
                })

                db.execute("""
                    UPDATE queued_activity

                    SET message_count =
                        message_count - ?

                    WHERE guild_id = ?
                    AND channel_id = ?
                    AND hour = ?
                """, (
                    submitted_count,
                    guild_id,
                    channel_id,
                    hour
                ))

            batch = {
                "batch_id": str(uuid4()),
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "events": events
            }

            db.execute("""
                INSERT INTO pending_batches (
                    batch_id,
                    payload,
                    created_at
                )

                VALUES (?, ?, ?)
            """, (
                batch["batch_id"],
                json.dumps(batch),
                batch["created_at"]
            ))

            db.execute("""
                DELETE FROM queued_activity
                WHERE message_count <= 0
            """)

            return batch

    def acknowledge_batch(self, batch_id):

        with self.connect() as db:

            db.execute("""
                DELETE FROM pending_batches
                WHERE batch_id = ?
            """, (batch_id,))

    async def flush(self):

        async with self.flush_lock:

            await asyncio.to_thread(
                self.expire_old_activity
            )

            batch = await asyncio.to_thread(
                self.prepare_batch
            )

            if batch is None:

                return

            try:

                response = await post(
                    "/discord/activity/batch",
                    batch
                )

                if response.get("status") in (
                    "recorded",
                    "already_processed"
                ):

                    await asyncio.to_thread(
                        self.acknowledge_batch,
                        batch["batch_id"]
                    )

                else:

                    print(
                        "Unexpected batch response; retained for retry."
                    )

            except httpx.HTTPStatusError as error:

                if error.response.status_code == 410:

                    print(
                        "Discarding expired batch:",
                        batch["batch_id"]
                    )

                    await asyncio.to_thread(
                        self.acknowledge_batch,
                        batch["batch_id"]
                    )

                else:

                    print(
                        "Activity batch retained for retry: HTTP",
                        error.response.status_code
                    )
            except httpx.HTTPError as error:

                print(
                    "Activity batch retained for retry:",
                    type(error).__name__
                )

    def get_queue_statistics(self):

        with self.connect() as db:

            queued = db.execute("""
                SELECT
                    COUNT(*),
                    COALESCE(SUM(message_count), 0)

                FROM queued_activity
            """).fetchone()

            pending = db.execute("""
                SELECT payload
                FROM pending_batches
            """).fetchall()

        pending_messages = sum(
            event["message_count"]

            for row in pending

            for event in json.loads(row[0])["events"]
        )

        return {
            "queued_records": queued[0],
            "queued_messages": queued[1],
            "pending_batches": len(pending),
            "pending_messages": pending_messages,
            "total_unsubmitted_messages": (
                queued[1] + pending_messages
            )
        }
    
    def expire_old_activity(self):

        cutoff = datetime.now(timezone.utc) - timedelta(
            days=MAX_BATCH_AGE_DAYS
        )

        oldest_hour = cutoff.replace(
            minute=0,
            second=0,
            microsecond=0
        )

        with self.connect() as db:

            queued_deleted = db.execute("""
                DELETE FROM queued_activity
                WHERE hour < ?
            """, (
                oldest_hour.isoformat(),
            )).rowcount

            batches_deleted = db.execute("""
                DELETE FROM pending_batches
                WHERE created_at < ?
            """, (
                cutoff.isoformat(),
            )).rowcount

        return {
            "queued_records_deleted": queued_deleted,
            "pending_batches_deleted": batches_deleted
    }
