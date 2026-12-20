import os
import sqlite3

import pytest


os.environ["ARGUS_API_KEY"] = "argus-test-key"
os.environ["DISCORD_TOKEN"] = "test-token"
os.environ["DISCORD_GUILD_IDS"] = "111111,222222"
os.environ["ARGUS_API_URL"] = "http://127.0.0.1:8000"
os.environ["ARGUS_CONTROL_GUILD_ID"] = "999999"
os.environ["ARGUS_OPERATOR_IDS"] = "123456"
os.environ["ARGUS_REPORTING_GUILD_IDS"] = "111111,222222"


@pytest.fixture
def test_db(tmp_path):

    from ontology.schema import initialize_ontology

    path = tmp_path / "test_argus.db"

    with sqlite3.connect(path) as db:

        db.executescript("""
            CREATE TABLE events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                event_type TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                value REAL,
                metadata TEXT
            );

            CREATE TABLE discord_activity (
                guild_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, channel_id, hour)
            );

            CREATE TABLE processed_batches (
                batch_id TEXT PRIMARY KEY,
                processed_at DATETIME
                    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE collection_coverage (
                guild_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                heartbeat_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, hour)
            );

            CREATE TABLE collection_heartbeats (
                guild_id TEXT NOT NULL,
                minute TEXT NOT NULL,
                PRIMARY KEY (guild_id, minute)
            );

            CREATE TABLE maintenance_log (
                maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                activity_deleted INTEGER NOT NULL,
                coverage_deleted INTEGER NOT NULL
            );
        """)

    initialize_ontology(path)

    return path


@pytest.fixture
def queue(tmp_path, monkeypatch):

    import ingestion

    monkeypatch.setattr(
        ingestion,
        "QUEUE_DB_PATH",
        tmp_path / "test_queue.db"
    )

    return ingestion.ActivityBuffer()


@pytest.fixture
def api_client(test_db, monkeypatch):

    import api

    from fastapi.testclient import TestClient

    monkeypatch.setattr(api, "DB_PATH", test_db)

    monkeypatch.setattr(
        api,
        "API_KEY",
        "argus-test-key"
    )

    return TestClient(api.app)


@pytest.fixture
def auth_headers():

    return {
        "x-api-key": "argus-test-key"
    }
