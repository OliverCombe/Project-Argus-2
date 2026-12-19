import sqlite3

from datetime import datetime, timezone, timedelta

import httpx


def test_record_activity(queue):

    queue.record("111111", "100")

    result = queue.get_queue_statistics()

    assert result["queued_records"] == 1
    assert result["queued_messages"] == 1


def test_activity_aggregation(queue):

    for _ in range(10):
        queue.record("111111", "100")

    result = queue.get_queue_statistics()

    assert result["queued_records"] == 1
    assert result["queued_messages"] == 10


def test_prepare_batch(queue):

    queue.record("111111", "100")

    batch = queue.prepare_batch()

    assert len(batch["events"]) == 1
    assert batch["events"][0]["message_count"] == 1
    assert "created_at" in batch
    assert "batch_id" in batch

    result = queue.get_queue_statistics()

    assert result["queued_messages"] == 0
    assert result["pending_messages"] == 1


def test_pending_batch_identity(queue):

    queue.record("111111", "100")

    first = queue.prepare_batch()
    second = queue.prepare_batch()

    assert first == second


def test_acknowledge_batch(queue):

    queue.record("111111", "100")

    batch = queue.prepare_batch()

    queue.acknowledge_batch(batch["batch_id"])

    result = queue.get_queue_statistics()

    assert result["total_unsubmitted_messages"] == 0


def test_empty_queue(queue):

    assert queue.prepare_batch() is None


def test_queue_survives_restart(queue):

    from ingestion import ActivityBuffer

    queue.record("111111", "100")

    original = queue.prepare_batch()

    restarted = ActivityBuffer()

    recovered = restarted.prepare_batch()

    assert original == recovered


async def test_backend_outage(queue, monkeypatch):

    async def failed_post(*args, **kwargs):

        raise httpx.ConnectError("Simulated outage")

    monkeypatch.setattr(
        "ingestion.post",
        failed_post
    )

    queue.record("111111", "100")

    await queue.flush()

    result = queue.get_queue_statistics()

    assert result["total_unsubmitted_messages"] == 1


async def test_successful_flush(queue, monkeypatch):

    async def successful_post(*args, **kwargs):

        return {"status": "recorded"}

    monkeypatch.setattr(
        "ingestion.post",
        successful_post
    )

    queue.record("111111", "100")

    await queue.flush()

    result = queue.get_queue_statistics()

    assert result["total_unsubmitted_messages"] == 0


async def test_duplicate_acknowledgement(queue, monkeypatch):

    async def duplicate_post(*args, **kwargs):

        return {"status": "already_processed"}

    monkeypatch.setattr(
        "ingestion.post",
        duplicate_post
    )

    queue.record("111111", "100")

    await queue.flush()

    assert (
        queue.get_queue_statistics()
        ["total_unsubmitted_messages"] == 0
    )


def test_expired_activity(queue):

    from config import MAX_BATCH_AGE_DAYS

    old_hour = (
        datetime.now(timezone.utc)
        - timedelta(days=MAX_BATCH_AGE_DAYS + 1)
    ).replace(
        minute=0,
        second=0,
        microsecond=0
    ).isoformat()

    with sqlite3.connect(queue.db_path) as db:

        db.execute("""
            INSERT INTO queued_activity
            (guild_id, channel_id, hour, message_count)
            VALUES (?, ?, ?, ?)
        """, ("111111", "100", old_hour, 10))

    queue.expire_old_activity()

    assert (
        queue.get_queue_statistics()
        ["total_unsubmitted_messages"] == 0
    )
