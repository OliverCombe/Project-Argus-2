import sqlite3

from datetime import datetime, timezone, timedelta

from config import (
    DB_PATH,
    ACTIVITY_RETENTION_DAYS
)


def run_maintenance():

    now = datetime.now(timezone.utc)

    cutoff = (
        now - timedelta(days=ACTIVITY_RETENTION_DAYS)
    ).isoformat()

    with sqlite3.connect(DB_PATH, timeout=30) as db:

        activity_deleted = db.execute("""
            DELETE FROM discord_activity
            WHERE hour < ?
        """, (cutoff,)).rowcount

        coverage_deleted = db.execute("""
            DELETE FROM collection_coverage
            WHERE hour < ?
        """, (cutoff,)).rowcount

        db.execute("""
            INSERT INTO maintenance_log (
                timestamp,
                activity_deleted,
                coverage_deleted
            )
            VALUES (?, ?, ?)
        """, (
            now.isoformat(),
            activity_deleted,
            coverage_deleted
        ))

        heartbeats_deleted = db.execute("""
            DELETE FROM collection_heartbeats
            WHERE minute < ?
        """, (cutoff,)).rowcount

    return {
        "timestamp": now.isoformat(),
        "activity_deleted": activity_deleted,
        "coverage_deleted": coverage_deleted,
        "heartbeats_deleted": heartbeats_deleted,
    }


if __name__ == "__main__":

    result = run_maintenance()

    print("ARGUS maintenance completed.")

    for key, value in result.items():
        print(f"{key}: {value}")
