import sqlite3

import pytest

from ontology.models import ObjectType

from ontology.query import OntologyQueryEngine

from ontology.synchronization import (
    OntologySynchronizer
)


@pytest.fixture
def engine(test_db):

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

    return OntologyQueryEngine(
        db_path=test_db,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )


def find(engine, object_type, external_id):

    return engine.repository.find_object(
        "discord",
        object_type,
        external_id
    )


def test_invalid_reporting_configuration(test_db):

    with pytest.raises(ValueError):

        OntologyQueryEngine(
            db_path=test_db,
            allowed_guilds={111111},
            reporting_guilds={222222}
        )


def test_visible_server(engine):

    server = find(
        engine, "server", "111111"
    )

    assert engine.is_visible(server)


def test_hidden_server(engine):

    server = find(
        engine, "server", "222222"
    )

    assert not engine.is_visible(server)


def test_visible_channel(engine):

    channel = find(
        engine, "channel", "100001"
    )

    assert engine.is_visible(channel)


def test_hidden_channel(engine):

    channel = find(
        engine, "channel", "200001"
    )

    assert not engine.is_visible(channel)


def test_visible_platform(engine):

    platform = find(
        engine, "platform", "discord"
    )

    assert engine.is_visible(platform)


def test_visible_data_source(engine):

    source = find(
        engine,
        "data_source",
        "discord_activity_collector"
    )

    assert engine.is_visible(source)


def test_get_authorized_object(engine):

    server = find(
        engine, "server", "111111"
    )

    result = engine.get_object(
        server.object_id
    )

    assert result.object_id == server.object_id


def test_get_unauthorized_object(engine):

    server = find(
        engine, "server", "222222"
    )

    with pytest.raises(LookupError):

        engine.get_object(server.object_id)


def test_get_nonexistent_object(engine):

    with pytest.raises(LookupError):

        engine.get_object("nonexistent")


def test_list_visible_servers(engine):

    servers = engine.list_objects(
        object_type=ObjectType.SERVER
    )

    assert len(servers) == 1
    assert servers[0].external_id == "111111"


def test_list_visible_channels(engine):

    channels = engine.list_objects(
        object_type=ObjectType.CHANNEL
    )

    assert len(channels) == 2


def test_list_all_visible_objects(engine):

    objects = engine.list_objects()

    assert len(objects) == 5


def test_platform_children_filtered(engine):

    platform = find(
        engine, "platform", "discord"
    )

    children = engine.get_children(
        platform.object_id
    )

    ids = {
        child.external_id
        for child in children
    }

    assert "111111" in ids
    assert "222222" not in ids
    assert "discord_activity_collector" in ids


def test_server_children(engine):

    server = find(
        engine, "server", "111111"
    )

    children = engine.get_children(
        server.object_id
    )

    assert len(children) == 2


def test_unauthorized_children_query(engine):

    server = find(
        engine, "server", "222222"
    )

    with pytest.raises(LookupError):

        engine.get_children(server.object_id)


def test_channel_parent(engine):

    channel = find(
        engine, "channel", "100001"
    )

    parent = engine.get_parent(
        channel.object_id
    )

    assert parent.external_id == "111111"


def test_platform_parent(engine):

    platform = find(
        engine, "platform", "discord"
    )

    assert engine.get_parent(
        platform.object_id
    ) is None


def test_descendants_filtered(engine):

    platform = find(
        engine, "platform", "discord"
    )

    descendants = engine.get_descendants(
        platform.object_id
    )

    ids = {
        obj.external_id
        for obj in descendants
    }

    assert "111111" in ids
    assert "100001" in ids
    assert "100002" in ids
    assert "222222" not in ids
    assert "200001" not in ids


def test_relationships_filtered(engine):

    platform = find(
        engine, "platform", "discord"
    )

    hidden_server = find(
        engine, "server", "222222"
    )

    relationships = engine.get_relationships(
        platform.object_id
    )

    assert len(relationships) == 2

    assert all(
        relationship.target_id != hidden_server.object_id
        for relationship in relationships
    )


def test_search_visible_object(engine):

    results = engine.search("111111")

    assert len(results) == 1
    assert results[0].external_id == "111111"


def test_search_hidden_object(engine):

    assert engine.search("222222") == []


def test_search_case_insensitive(engine):

    results = engine.search(
        "DISCORD",
        object_type=ObjectType.PLATFORM
    )

    assert len(results) == 1


def test_empty_search(engine):

    with pytest.raises(ValueError):

        engine.search("   ")


def test_excessively_long_search(engine):

    with pytest.raises(ValueError):

        engine.search("a" * 201)


def test_no_reporting_authorization(engine):

    restricted = OntologyQueryEngine(
        db_path=engine.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds=set()
    )

    assert restricted.list_objects() == []


def test_stale_collection_authorization(engine):

    restricted = OntologyQueryEngine(
        db_path=engine.db_path,
        allowed_guilds={111111},
        reporting_guilds={111111}
    )

    server = find(
        engine, "server", "222222"
    )

    assert not restricted.is_visible(server)
