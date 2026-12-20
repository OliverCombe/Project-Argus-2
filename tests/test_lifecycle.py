import sqlite3

import pytest

import ontology.lifecycle as lifecycle

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType
)

from ontology.schema import initialize_ontology

from ontology.synchronization import (
    OntologySynchronizer
)


@pytest.fixture
def synchronizer(tmp_path, monkeypatch):

    db_path = tmp_path / "lifecycle.db"

    monkeypatch.setattr(
        lifecycle,
        "is_authorized_guild",
        lambda guild_id: str(guild_id) == "222222"
    )

    with sqlite3.connect(db_path) as db:

        db.execute("""
            CREATE TABLE discord_activity (
                guild_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                message_count INTEGER NOT NULL,

                PRIMARY KEY (
                    guild_id,
                    channel_id,
                    hour
                )
            )
        """)

        db.executemany("""
            INSERT INTO discord_activity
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

    initialize_ontology(db_path)

    sync = OntologySynchronizer(
        db_path=db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111, 222222}
    )

    sync.synchronize()

    return sync


def delete_server(synchronizer):

    return lifecycle.delete_guild_ontology(
        "111111",
        synchronizer.db_path
    )


def test_delete_server(synchronizer):

    delete_server(synchronizer)

    assert synchronizer.repository.find_object(
        "discord",
        "server",
        "111111"
    ) is None


def test_delete_channels(synchronizer):

    delete_server(synchronizer)

    for channel_id in ("100001", "100002"):

        assert synchronizer.repository.find_object(
            "discord",
            "channel",
            channel_id
        ) is None


def test_preserve_other_server(synchronizer):

    delete_server(synchronizer)

    assert synchronizer.repository.find_object(
        "discord",
        "server",
        "222222"
    ) is not None


def test_preserve_other_channels(synchronizer):

    delete_server(synchronizer)

    assert synchronizer.repository.find_object(
        "discord",
        "channel",
        "200001"
    ) is not None


def test_preserve_platform(synchronizer):

    delete_server(synchronizer)

    assert synchronizer.repository.find_object(
        "discord",
        "platform",
        "discord"
    ) is not None


def test_preserve_data_source(synchronizer):

    delete_server(synchronizer)

    assert synchronizer.repository.find_object(
        "discord",
        "data_source",
        "discord_activity_collector"
    ) is not None


def test_relationship_cleanup(synchronizer):

    result = delete_server(synchronizer)

    assert result[
        "ontology_relationships_deleted"
    ] == 3


def test_deletion_summary(synchronizer):

    result = delete_server(synchronizer)

    assert result == {
        "ontology_servers_deleted": 1,
        "ontology_channels_deleted": 2,
        "ontology_relationships_deleted": 3
    }


def test_idempotent_deletion(synchronizer):

    delete_server(synchronizer)

    result = delete_server(synchronizer)

    assert all(
        value == 0
        for value in result.values()
    )


def test_authorized_server_protection(synchronizer):

    with pytest.raises(PermissionError):

        lifecycle.delete_guild_ontology(
            "222222",
            synchronizer.db_path
        )


def test_orphaned_channel_cleanup(synchronizer):

    synchronizer.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.CHANNEL,
            platform=PlatformType.DISCORD,
            external_id="100003",
            name="Orphaned Channel",
            properties={
                "guild_id": "111111"
            }
        )
    )

    result = delete_server(synchronizer)

    assert result[
        "ontology_channels_deleted"
    ] == 3


def test_cross_platform_preservation(synchronizer):

    roblox = synchronizer.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.SERVER,
            platform=PlatformType.ROBLOX,
            external_id="111111",
            name="Roblox Server"
        )
    )

    delete_server(synchronizer)

    assert synchronizer.repository.get_object(
        roblox.object_id
    ) is not None


def test_missing_ontology_schema(tmp_path, monkeypatch):

    monkeypatch.setattr(
        lifecycle,
        "is_authorized_guild",
        lambda guild_id: False
    )

    db_path = tmp_path / "empty.db"

    with sqlite3.connect(db_path):
        pass

    result = lifecycle.delete_guild_ontology(
        "111111",
        db_path
    )

    assert all(
        value == 0
        for value in result.values()
    )


def test_foreign_key_integrity(synchronizer):

    delete_server(synchronizer)

    with sqlite3.connect(
        synchronizer.db_path
    ) as db:

        violations = db.execute("""
            PRAGMA foreign_key_check
        """).fetchall()

    assert violations == []
