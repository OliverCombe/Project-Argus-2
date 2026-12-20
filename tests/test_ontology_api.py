import sqlite3

import pytest

from ontology.query import OntologyQueryEngine
from ontology.synchronization import OntologySynchronizer


@pytest.fixture
def query_engine(
    api_client,
    test_db,
    monkeypatch
):

    import api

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

    engine = OntologyQueryEngine(
        db_path=test_db,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    monkeypatch.setattr(
        api.app.state,
        "ontology_query_engine",
        engine,
        raising=False
    )

    return engine


def find(engine, object_type, external_id):

    return engine.repository.find_object(
        "discord",
        object_type,
        external_id
    )


def test_list_requires_authentication(api_client):

    response = api_client.get(
        "/ontology/objects"
    )

    assert response.status_code == 401


def test_list_invalid_api_key(api_client):

    response = api_client.get(
        "/ontology/objects",
        headers={"x-api-key": "invalid"}
    )

    assert response.status_code == 401


def test_query_engine_unavailable(
    api_client,
    auth_headers,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api.app.state,
        "ontology_query_engine",
        None,
        raising=False
    )

    response = api_client.get(
        "/ontology/objects",
        headers=auth_headers
    )

    assert response.status_code == 503


def test_list_objects(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_objects"] == 5
    assert len(result["objects"]) == 5


def test_list_hides_unauthorized_objects(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        headers=auth_headers
    )

    external_ids = {
        obj["external_id"]
        for obj in response.json()["objects"]
    }

    assert "111111" in external_ids
    assert "100001" in external_ids

    assert "222222" not in external_ids
    assert "200001" not in external_ids


def test_filter_servers(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"object_type": "server"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_objects"] == 1

    assert result["objects"][0]["external_id"] == (
        "111111"
    )


def test_filter_channels(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"object_type": "channel"},
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_objects"] == 2


def test_filter_platform(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"platform": "discord"},
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_objects"] == 5


def test_unsupported_platform_empty(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"platform": "roblox"},
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json() == {
        "total_objects": 0,
        "objects": []
    }


def test_invalid_object_type(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"object_type": "invalid"},
        headers=auth_headers
    )

    assert response.status_code == 422


def test_invalid_platform(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={"platform": "invalid"},
        headers=auth_headers
    )

    assert response.status_code == 422


def test_get_object_requires_authentication(
    api_client,
    query_engine
):

    server = find(
        query_engine,
        "server",
        "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}"
    )

    assert response.status_code == 401


def test_get_authorized_object(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine,
        "server",
        "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["object_id"] == server.object_id
    assert result["external_id"] == "111111"
    assert result["object_type"] == "server"


def test_get_unauthorized_object(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine,
        "server",
        "222222"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}",
        headers=auth_headers
    )

    assert response.status_code == 404


def test_get_nonexistent_object(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects/nonexistent",
        headers=auth_headers
    )

    assert response.status_code == 404


def test_hidden_and_missing_indistinguishable(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine,
        "server",
        "222222"
    )

    hidden = api_client.get(
        f"/ontology/objects/{server.object_id}",
        headers=auth_headers
    )

    missing = api_client.get(
        "/ontology/objects/nonexistent",
        headers=auth_headers
    )

    assert hidden.status_code == missing.status_code

    assert hidden.json() == missing.json()


def test_get_unauthorized_channel(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine,
        "channel",
        "200001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}",
        headers=auth_headers
    )

    assert response.status_code == 404


def test_get_authorized_channel(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine,
        "channel",
        "100001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["object_type"] == "channel"


def test_combined_filters(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={
            "platform": "discord",
            "object_type": "channel"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_objects"] == 2


def test_empty_reporting_scope(
    api_client,
    auth_headers,
    query_engine,
    monkeypatch
):

    import api

    restricted = OntologyQueryEngine(
        db_path=query_engine.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds=set()
    )

    monkeypatch.setattr(
        api.app.state,
        "ontology_query_engine",
        restricted
    )

    response = api_client.get(
        "/ontology/objects",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json() == {
        "total_objects": 0,
        "objects": []
    }

@pytest.mark.parametrize(
    "endpoint",
    [
        "children",
        "parent",
        "descendants",
        "relationships"
    ]
)
def test_graph_requires_authentication(
    api_client,
    query_engine,
    endpoint
):

    platform = find(
        query_engine, "platform", "discord"
    )

    response = api_client.get(
        f"/ontology/objects/{platform.object_id}/{endpoint}"
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "children",
        "parent",
        "descendants",
        "relationships"
    ]
)
def test_graph_hidden_object(
    api_client,
    auth_headers,
    query_engine,
    endpoint
):

    server = find(
        query_engine, "server", "222222"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/{endpoint}",
        headers=auth_headers
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    [
        "children",
        "parent",
        "descendants",
        "relationships"
    ]
)
def test_graph_missing_object(
    api_client,
    auth_headers,
    query_engine,
    endpoint
):

    response = api_client.get(
        f"/ontology/objects/nonexistent/{endpoint}",
        headers=auth_headers
    )

    assert response.status_code == 404

def test_api_platform_children(
    api_client,
    auth_headers,
    query_engine
):

    platform = find(
        query_engine, "platform", "discord"
    )

    response = api_client.get(
        f"/ontology/objects/{platform.object_id}/children",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_children"] == 2

    ids = {
        obj["external_id"]
        for obj in result["children"]
    }

    assert ids == {
        "111111",
        "discord_activity_collector"
    }


def test_api_server_children(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/children",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_children"] == 2

    assert {
        obj["external_id"]
        for obj in result["children"]
    } == {"100001", "100002"}


def test_api_channel_has_no_children(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine, "channel", "100001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/children",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json() == {
        "object_id": channel.object_id,
        "total_children": 0,
        "children": []
    }


def test_api_channel_parent(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine, "channel", "100001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/parent",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["parent"]["external_id"] == (
        "111111"
    )


def test_api_server_parent(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/parent",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["parent"]["external_id"] == (
        "discord"
    )


def test_api_platform_has_no_parent(
    api_client,
    auth_headers,
    query_engine
):

    platform = find(
        query_engine, "platform", "discord"
    )

    response = api_client.get(
        f"/ontology/objects/{platform.object_id}/parent",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["parent"] is None

def test_api_platform_descendants(
    api_client,
    auth_headers,
    query_engine
):

    platform = find(
        query_engine, "platform", "discord"
    )

    response = api_client.get(
        f"/ontology/objects/{platform.object_id}/descendants",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_descendants"] == 4

    ids = {
        obj["external_id"]
        for obj in result["descendants"]
    }

    assert ids == {
        "111111",
        "100001",
        "100002",
        "discord_activity_collector"
    }


def test_api_server_descendants(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/descendants",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_descendants"] == 2


def test_api_channel_has_no_descendants(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine, "channel", "100001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/descendants",
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_descendants"] == 0

    assert response.json()["descendants"] == []

def test_api_platform_relationships(
    api_client,
    auth_headers,
    query_engine
):

    platform = find(
        query_engine, "platform", "discord"
    )

    hidden = find(
        query_engine, "server", "222222"
    )

    response = api_client.get(
        f"/ontology/objects/{platform.object_id}/relationships",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_relationships"] == 2
    assert result["incoming"] == []
    assert len(result["outgoing"]) == 2

    assert all(
        relationship["target_id"] != hidden.object_id
        for relationship in result["outgoing"]
    )


def test_api_server_relationships(
    api_client,
    auth_headers,
    query_engine
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/relationships",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_relationships"] == 3
    assert len(result["incoming"]) == 1
    assert len(result["outgoing"]) == 2


def test_api_channel_relationships(
    api_client,
    auth_headers,
    query_engine
):

    channel = find(
        query_engine, "channel", "100001"
    )

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/relationships",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_relationships"] == 1
    assert result["outgoing"] == []

    relationship = result["incoming"][0]

    assert relationship["source_id"] == server.object_id
    assert relationship["target_id"] == channel.object_id
    assert relationship["relationship_type"] == "contains"

@pytest.mark.parametrize(
    "endpoint",
    [
        "children",
        "parent",
        "descendants",
        "relationships"
    ]
)
def test_graph_hidden_and_missing_indistinguishable(
    api_client,
    auth_headers,
    query_engine,
    endpoint
):

    hidden = find(
        query_engine, "channel", "200001"
    )

    hidden_response = api_client.get(
        f"/ontology/objects/{hidden.object_id}/{endpoint}",
        headers=auth_headers
    )

    missing_response = api_client.get(
        f"/ontology/objects/nonexistent/{endpoint}",
        headers=auth_headers
    )

    assert hidden_response.status_code == 404
    assert missing_response.status_code == 404

    assert hidden_response.json() == missing_response.json()


