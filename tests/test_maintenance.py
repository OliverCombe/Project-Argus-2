import sqlite3

from datetime import datetime, timezone, timedelta


def test_activity_retention(test_db, monkeypatch):

    import maintenance

    from config import ACTIVITY_RETENTION_DAYS

    monkeypatch.setattr(
        maintenance,
        "DB_PATH",
        test_db
    )

    now = datetime.now(timezone.utc)

    old_hour = (
        now - timedelta(days=ACTIVITY_RETENTION_DAYS + 1)
    ).isoformat()

    recent_hour = now.isoformat()

    with sqlite3.connect(test_db) as db:

        db.executemany("""
            INSERT INTO discord_activity
            (guild_id, channel_id, hour, message_count)
            VALUES (?, ?, ?, ?)
        """, [
            ("111111", "100", old_hour, 5),
            ("111111", "100", recent_hour, 10)
        ])

    maintenance.run_maintenance()

    with sqlite3.connect(test_db) as db:

        records = db.execute("""
            SELECT message_count
            FROM discord_activity
        """).fetchall()

    assert records == [(10,)]


def test_processed_batch_retention(test_db, monkeypatch):

    import maintenance

    from config import BATCH_RETENTION_DAYS

    monkeypatch.setattr(
        maintenance,
        "DB_PATH",
        test_db
    )

    now = datetime.now(timezone.utc)

    old_timestamp = (
        now - timedelta(days=BATCH_RETENTION_DAYS + 1)
    ).strftime("%Y-%m-%d %H:%M:%S")

    recent_timestamp = now.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    with sqlite3.connect(test_db) as db:

        db.executemany("""
            INSERT INTO processed_batches
            (batch_id, processed_at)
            VALUES (?, ?)
        """, [
            ("old-batch", old_timestamp),
            ("recent-batch", recent_timestamp)
        ])

    maintenance.run_maintenance()

    with sqlite3.connect(test_db) as db:

        records = db.execute("""
            SELECT batch_id
            FROM processed_batches
        """).fetchall()

    assert records == [("recent-batch",)]


def test_maintenance_logging(test_db, monkeypatch):

    import maintenance

    monkeypatch.setattr(
        maintenance,
        "DB_PATH",
        test_db
    )

    maintenance.run_maintenance()

    with sqlite3.connect(test_db) as db:

        count = db.execute("""
            SELECT COUNT(*)
            FROM maintenance_log
        """).fetchone()[0]

    assert count == 1
