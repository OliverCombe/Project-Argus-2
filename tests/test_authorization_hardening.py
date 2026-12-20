import sqlite3

import pytest

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType,
    RelationshipType
)

from ontology.query import OntologyQueryEngine
from ontology.resolver import ObservationResolver
from ontology.synchronization import OntologySynchronizer


@pytest.fixture
def engine(test_db):

    with sqlite3.connect(test_db) as db:

        db.execute("""
            INSERT INTO discord_activity (
                guild_id,
                channel_id,
                hour,
                message_count
            )
            VALUES (?, ?, ?, ?)
        """, (
            "111111",
            "100001",
            "2026-01-01T00:00:00+00:00",
            20
        ))

    synchronizer = OntologySynchronizer(
        db_path=test_db,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    synchronizer.synchronize()

    return OntologyQueryEngine(
        db_path=test_db,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )


@pytest.fixture
def resolver(engine):

    return ObservationResolver(
        db_path=engine.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )


def find(engine, object_type, external_id):

    return engine.repository.find_object(
        "discord",
        object_type,
        external_id
    )


def detach_object(engine, obj):

    relationships = (
        engine.repository.get_incoming_relationships(
            obj.object_id
        )
    )

    for relationship in relationships:

        if relationship.relationship_type == RelationshipType.CONTAINS:

            engine.repository.delete_relationship(
                relationship.relationship_id
            )


def test_valid_server_visible(engine):

    server = find(
        engine, "server", "111111"
    )

    assert engine.is_visible(server)


def test_valid_channel_visible(engine):

    channel = find(
        engine, "channel", "100001"
    )

    assert engine.is_visible(channel)


def test_detached_server_hidden(engine):

    server = find(
        engine, "server", "111111"
    )

    detach_object(engine, server)

    assert not engine.is_visible(server)


def test_detached_channel_hidden(engine):

    channel = find(
        engine, "channel", "100001"
    )

    detach_object(engine, channel)

    assert not engine.is_visible(channel)


def test_channel_under_detached_server_hidden(engine):

    server = find(
        engine, "server", "111111"
    )

    channel = find(
        engine, "channel", "100001"
    )

    detach_object(engine, server)

    assert not engine.is_visible(channel)


def test_incorrect_channel_guild_hidden(engine):

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties["guild_id"] = "222222"

    channel = engine.repository.upsert_object(
        channel
    )

    assert not engine.is_visible(channel)


def test_missing_channel_guild_hidden(engine):

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties = {}

    channel = engine.repository.upsert_object(
        channel
    )

    assert not engine.is_visible(channel)


def test_noncanonical_platform_hidden(engine):

    platform = engine.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.PLATFORM,
            name="Noncanonical Platform",
            external_id="alternate-discord",
            platform=PlatformType.DISCORD
        )
    )

    assert not engine.is_visible(platform)


def test_server_under_noncanonical_platform_hidden(engine):

    server = find(
        engine, "server", "111111"
    )

    detach_object(engine, server)

    platform = engine.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.PLATFORM,
            name="Noncanonical Platform",
            external_id="alternate-discord",
            platform=PlatformType.DISCORD
        )
    )

    engine.repository.create_relationship(
        platform.object_id,
        server.object_id,
        RelationshipType.CONTAINS
    )

    assert not engine.is_visible(server)


def test_unrecognized_data_source_hidden(engine):

    platform = find(
        engine, "platform", "discord"
    )

    source = engine.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.DATA_SOURCE,
            name="Unrecognized Source",
            external_id="unrecognized_source",
            platform=PlatformType.DISCORD
        )
    )

    engine.repository.create_relationship(
        platform.object_id,
        source.object_id,
        RelationshipType.CONTAINS
    )

    assert not engine.is_visible(source)


def test_detached_data_source_hidden(engine):

    source = find(
        engine,
        "data_source",
        "discord_activity_collector"
    )

    detach_object(engine, source)

    assert not engine.is_visible(source)


def test_canonical_platform_hidden_without_valid_servers(engine):

    server = find(
        engine, "server", "111111"
    )

    platform = find(
        engine, "platform", "discord"
    )

    detach_object(engine, server)

    assert not engine.is_visible(platform)


def test_invalid_channel_excluded_from_search(engine):

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties["guild_id"] = "222222"

    engine.repository.upsert_object(channel)

    assert engine.search("100001") == []


def test_invalid_channel_excluded_from_children(engine):

    server = find(
        engine, "server", "111111"
    )

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties = {}

    engine.repository.upsert_object(channel)

    assert engine.get_children(
        server.object_id
    ) == []


def test_invalid_channel_excluded_from_relationships(engine):

    server = find(
        engine, "server", "111111"
    )

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties = {}

    engine.repository.upsert_object(channel)

    relationships = engine.get_relationships(
        server.object_id
    )

    assert all(
        relationship.target_id != channel.object_id
        for relationship in relationships
    )


def test_resolver_accepts_valid_server(engine, resolver):

    server = find(
        engine, "server", "111111"
    )

    obj, parent = resolver.resolve_object(
        server.object_id
    )

    assert obj.object_id == server.object_id
    assert parent.object_id == server.object_id


def test_resolver_rejects_detached_server(engine, resolver):

    server = find(
        engine, "server", "111111"
    )

    detach_object(engine, server)

    with pytest.raises(PermissionError):

        resolver.resolve_object(server.object_id)


def test_resolver_rejects_incorrect_channel_guild(engine, resolver):

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties["guild_id"] = "222222"

    engine.repository.upsert_object(channel)

    with pytest.raises(PermissionError):

        resolver.resolve_object(channel.object_id)


def test_resolver_rejects_missing_channel_guild(engine, resolver):

    channel = find(
        engine, "channel", "100001"
    )

    channel.properties = {}

    engine.repository.upsert_object(channel)

    with pytest.raises(PermissionError):

        resolver.resolve_object(channel.object_id)


def test_resolver_rejects_channel_under_detached_server(engine, resolver):

    server = find(
        engine, "server", "111111"
    )

    channel = find(
        engine, "channel", "100001"
    )

    detach_object(engine, server)

    with pytest.raises(PermissionError):

        resolver.resolve_object(channel.object_id)
