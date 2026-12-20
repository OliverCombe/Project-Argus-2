import sqlite3

import pytest

import ontology.lifecycle as lifecycle

from ontology.models import (
    ObjectType,
    PlatformType
)

from ontology.schema import initialize_ontology

from ontology.synchronization import (
    OntologySynchronizer
)


@pytest.fixture
def environment(test_db):

    initialize_ontology(test_db)

    with sqlite3.connect(test_db) as db:

        db.executemany("""
            INSERT INTO discord_activity (
                guild_id,
                channel_id,
                hour,
                message_count
            )
            VALUES (?, ?, ?, ?)
        """, [
            (
                "111111",
                "100001",
                "2026-01-01T00:00:00+00:00",
                20
            ),
            (
                "111111",
                "100002",
                "2026-01-01T00:00:00+00:00",
                30
            ),
            (
                "222222",
                "200001",
                "2026-01-01T00:00:00+00:00",
                50
            )
        ])

    synchronizer = OntologySynchronizer(
        db_path=test_db,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111, 222222}
    )

    synchronizer.synchronize()

    return synchronizer


@pytest.fixture
def restricted(environment, monkeypatch):

    monkeypatch.setattr(
        lifecycle,
        "is_authorized_guild",
        lambda guild_id: str(guild_id) == "111111"
    )

    return OntologySynchronizer(
        db_path=environment.db_path,
        allowed_guilds={111111},
        reporting_guilds={111111}
    )


def test_remove_unauthorized_server(restricted):

    restricted.synchronize()

    assert restricted.repository.find_object(
        "discord",
        "server",
        "222222"
    ) is None


def test_remove_unauthorized_channels(restricted):

    restricted.synchronize()

    assert restricted.repository.find_object(
        "discord",
        "channel",
        "200001"
    ) is None


def test_preserve_authorized_server(restricted):

    restricted.synchronize()

    assert restricted.repository.find_object(
        "discord",
        "server",
        "111111"
    ) is not None


def test_preserve_authorized_channels(restricted):

    restricted.synchronize()

    for channel_id in ("100001", "100002"):

        assert restricted.repository.find_object(
            "discord",
            "channel",
            channel_id
        ) is not None


def test_reconciliation_summary(restricted):

    result = restricted.synchronize()

    assert result["servers_removed"] == 1
    assert result["channels_removed"] == 1
    assert result["relationships_removed"] == 2


def test_reconciliation_idempotence(restricted):

    restricted.synchronize()

    result = restricted.synchronize()

    assert result["servers_removed"] == 0
    assert result["channels_removed"] == 0
    assert result["relationships_removed"] == 0


def test_unauthorized_server_not_recreated(restricted):

    for _ in range(3):

        restricted.synchronize()

    assert restricted.repository.find_object(
        "discord",
        "server",
        "222222"
    ) is None


def test_preserve_historical_telemetry(restricted):

    restricted.synchronize()

    with sqlite3.connect(restricted.db_path) as db:

        count = db.execute("""
            SELECT COUNT(*)
            FROM discord_activity
            WHERE guild_id = ?
        """, ("222222",)).fetchone()[0]

    assert count == 1


def test_reporting_revocation(environment):

    synchronizer = OntologySynchronizer(
        db_path=environment.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    synchronizer.synchronize()

    server = synchronizer.repository.find_object(
        "discord",
        "server",
        "222222"
    )

    assert server is not None
    assert server.properties["collection_enabled"] is True
    assert server.properties["reporting_enabled"] is False


def test_reporting_restoration(environment):

    restricted_reporting = OntologySynchronizer(
        db_path=environment.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    restricted_reporting.synchronize()

    environment.synchronize()

    server = environment.repository.find_object(
        "discord",
        "server",
        "222222"
    )

    assert server.properties["reporting_enabled"] is True


def test_preserve_platform(restricted):

    restricted.synchronize()

    platforms = restricted.repository.list_objects(
        object_type=ObjectType.PLATFORM,
        platform=PlatformType.DISCORD
    )

    assert len(platforms) == 1


def test_preserve_data_source(restricted):

    restricted.synchronize()

    sources = restricted.repository.list_objects(
        object_type=ObjectType.DATA_SOURCE,
        platform=PlatformType.DISCORD
    )

    assert len(sources) == 1


def test_foreign_key_integrity(restricted):

    restricted.synchronize()

    with sqlite3.connect(restricted.db_path) as db:

        violations = db.execute("""
            PRAGMA foreign_key_check
        """).fetchall()

    assert violations == []


def test_reauthorization(environment, restricted):

    restricted.synchronize()

    environment.synchronize()

    assert environment.repository.find_object(
        "discord",
        "server",
        "222222"
    ) is not None

    assert environment.repository.find_object(
        "discord",
        "channel",
        "200001"
    ) is not None
