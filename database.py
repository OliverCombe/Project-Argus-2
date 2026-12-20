
import sqlite3
from pathlib import Path

from ontology.schema import initialize_ontology

DB_PATH = Path(__file__).resolve().parent / "argus.db"

with sqlite3.connect(DB_PATH) as db:

    db.execute("""
        CREATE TABLE IF NOT EXISTS events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            event_type TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            value REAL,
            metadata TEXT
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS discord_activity (
            guild_id TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            hour TEXT NOT NULL,
            message_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (guild_id, channel_id, hour)
        )
    """)

    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_activity_hour
        ON discord_activity(hour)
    """)


    db.execute("""
        CREATE TABLE IF NOT EXISTS processed_batches (
            batch_id TEXT PRIMARY KEY,
            payload_sha256 TEXT,
            processed_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS collection_coverage (
            guild_id TEXT NOT NULL,
            hour TEXT NOT NULL,
            heartbeat_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (guild_id, hour)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS maintenance_log (
            maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            activity_deleted INTEGER NOT NULL,
            coverage_deleted INTEGER NOT NULL
        )
    """)

    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_coverage_hour
        ON collection_coverage(hour)
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS collection_heartbeats (
            guild_id TEXT NOT NULL,
            minute TEXT NOT NULL,
            PRIMARY KEY (guild_id, minute)
        )
    """)

    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_heartbeat_minute
        ON collection_heartbeats(minute)
    """)

initialize_ontology(DB_PATH)

print("ARGUS database initialized.")
