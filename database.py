
import sqlite3
from pathlib import Path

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

print("ARGUS database initialized.")
