import sqlite3

import pytest

from ontology.models import ObjectType

from ontology.schema import initialize_ontology

from ontology.synchronization import (
    OntologySynchronizer
)


@pytest.fixture
def synchronizer(tmp_path):

    db_path = tmp_path / "synchronization.db"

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
                "100001",
                "2026-01-01T01:00:00+00:00",
                30
            ),

            (
                "111111",
                "100002",
                "2026-01-01T00:00:00+00:00",
                10
            ),

            (
                "222222",
                "200001",
                "2026-01-01T00:00:00+00:00",
                50
            ),

            (
                "999999",
                "900001",
                "2026-01-01T00:00:00+00:00",
                100
            )

        ])

    initialize_ontology(db_path)

    return OntologySynchronizer(
        db_path=db_path,
        allowed_guilds={
            111111,
            222222,
            333333
        },
        reporting_guilds={
            111111
        }
    )


def test_platform_registration(synchronizer):

    synchronizer.synchronize()

    platform = synchronizer.repository.find_object(
        "discord",
        "platform",
        "discord"
    )

    assert platform is not None
    assert platform.name == "Discord"


def test_server_registration(synchronizer):

    synchronizer.synchronize()

    servers = synchronizer.repository.list_objects(
        object_type="server"
    )

    assert len(servers) == 3


def test_channel_registration(synchronizer):

    synchronizer.synchronize()

    channels = synchronizer.repository.list_objects(
        object_type="channel"
    )

    assert len(channels) == 3


def test_unauthorized_server_exclusion(synchronizer):

    synchronizer.synchronize()

    server = synchronizer.repository.find_object(
        "discord",
        "server",
        "999999"
    )

    assert server is None


def test_unauthorized_channel_exclusion(synchronizer):

    synchronizer.synchronize()

    channel = synchronizer.repository.find_object(
        "discord",
        "channel",
        "900001"
    )

    assert channel is None


def test_channel_deduplication(synchronizer):

    synchronizer.synchronize()

    channels = synchronizer.repository.list_objects(
        object_type="channel"
    )

    matching = [
        channel
        for channel in channels
        if channel.external_id == "100001"
    ]

    assert len(matching) == 1


def test_server_without_activity(synchronizer):

    synchronizer.synchronize()

    server = synchronizer.repository.find_object(
        "discord",
        "server",
        "333333"
    )

    assert server is not None

    assert synchronizer.repository.get_children(
        server.object_id
    ) == []


def test_reporting_permissions(synchronizer):

    synchronizer.synchronize()

    reporting = synchronizer.repository.find_object(
        "discord",
        "server",
        "111111"
    )

    nonreporting = synchronizer.repository.find_object(
        "discord",
        "server",
        "222222"
    )

    assert reporting.properties["reporting_enabled"]

    assert not nonreporting.properties[
        "reporting_enabled"
    ]


def test_channel_parent(synchronizer):

    synchronizer.synchronize()

    channel = synchronizer.repository.find_object(
        "discord",
        "channel",
        "100001"
    )

    parent = synchronizer.repository.get_parent(
        channel.object_id
    )

    assert parent.external_id == "111111"

    assert parent.object_type == ObjectType.SERVER


def test_platform_descendants(synchronizer):

    synchronizer.synchronize()

    platform = synchronizer.repository.find_object(
        "discord",
        "platform",
        "discord"
    )

    descendants = (
        synchronizer.repository.get_descendants(
            platform.object_id
        )
    )

    assert len(descendants) == 7


def test_synchronization_idempotence(synchronizer):

    synchronizer.synchronize()

    first = {
        obj.object_id
        for obj in synchronizer.repository.list_objects()
    }

    synchronizer.synchronize()

    second = {
        obj.object_id
        for obj in synchronizer.repository.list_objects()
    }

    assert first == second
    assert len(second) == 8


def test_data_source_registration(synchronizer):

    synchronizer.synchronize()

    source = synchronizer.repository.find_object(
        "discord",
        "data_source",
        "discord_activity_collector"
    )

    assert source is not None

    assert source.properties[
        "observation_type"
    ] == "aggregate_activity"


def test_synchronization_summary(synchronizer):

    result = synchronizer.synchronize()

    assert result == {
        "platform": "Discord",
        "servers_synchronized": 3,
        "channels_synchronized": 3,
        "data_sources_synchronized": 1,
        "servers_removed": 0,
        "channels_removed": 0,
        "relationships_removed": 0
    }


def test_unauthorized_registration(synchronizer):

    platform = synchronizer.register_platform()

    with pytest.raises(PermissionError):

        synchronizer.register_server(
            platform,
            "999999"
        )


def test_invalid_reporting_configuration(synchronizer):

    with pytest.raises(ValueError):

        OntologySynchronizer(
            db_path=synchronizer.db_path,
            allowed_guilds={111111},
            reporting_guilds={999999}
        )


def test_name_preservation(synchronizer):

    synchronizer.synchronize()

    server = synchronizer.repository.find_object(
        "discord",
        "server",
        "111111"
    )

    server.name = "Renamed Server"

    synchronizer.repository.upsert_object(server)

    synchronizer.synchronize()

    updated = synchronizer.repository.find_object(
        "discord",
        "server",
        "111111"
    )

    assert updated.name == "Renamed Server"

    assert updated.object_id == server.object_id
