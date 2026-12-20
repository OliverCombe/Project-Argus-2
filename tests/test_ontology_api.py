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
        "returned_objects": 0,
        "limit": 50,
        "offset": 0,
        "has_more": False,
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
        "returned_objects": 0,
        "limit": 50,
        "offset": 0,
        "has_more": False,
        "objects": []
    }

    assert response.json() == {
        "total_objects": 0,
        "returned_objects": 0,
        "limit": 50,
        "offset": 0,
        "has_more": False,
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
        "returned_children": 0,
        "limit": 50,
        "offset": 0,
        "has_more": False,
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

def test_search_requires_authentication(api_client):

    response = api_client.get(
        "/ontology/search",
        params={"q": "discord"}
    )

    assert response.status_code == 401


def test_search_invalid_api_key(api_client):

    response = api_client.get(
        "/ontology/search",
        params={"q": "discord"},
        headers={"x-api-key": "invalid"}
    )

    assert response.status_code == 401


def test_search_visible_server(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "111111"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_matches"] == 1
    assert result["returned_matches"] == 1
    assert result["objects"][0]["external_id"] == "111111"


def test_search_hidden_server(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "222222"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_matches"] == 0
    assert result["objects"] == []


def test_search_hidden_channel(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "200001"},
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 0


def test_search_case_insensitive(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "DISCORD",
            "object_type": "platform"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 1


def test_search_no_matches(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "nonexistent-object"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_matches"] == 0
    assert result["returned_matches"] == 0
    assert result["has_more"] is False
    assert result["objects"] == []

def test_search_object_type_filter(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "object_type": "channel"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_matches"] == 2

    assert all(
        obj["object_type"] == "channel"
        for obj in result["objects"]
    )


def test_search_platform_filter(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "platform": "discord"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 2


def test_search_unsupported_platform(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "platform": "roblox"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 0


def test_search_combined_filters(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "platform": "discord",
            "object_type": "channel"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 2

def test_search_default_pagination(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "channel"},
        headers=auth_headers
    )

    result = response.json()

    assert response.status_code == 200
    assert result["limit"] == 50
    assert result["offset"] == 0
    assert result["returned_matches"] == 2
    assert result["has_more"] is False


def test_search_first_page(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "limit": 1
        },
        headers=auth_headers
    )

    result = response.json()

    assert response.status_code == 200
    assert result["total_matches"] == 2
    assert result["returned_matches"] == 1
    assert result["has_more"] is True


def test_search_second_page(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "limit": 1,
            "offset": 1
        },
        headers=auth_headers
    )

    result = response.json()

    assert response.status_code == 200
    assert result["total_matches"] == 2
    assert result["returned_matches"] == 1
    assert result["has_more"] is False


def test_search_pages_do_not_overlap(
    api_client,
    auth_headers,
    query_engine
):

    first = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "limit": 1,
            "offset": 0
        },
        headers=auth_headers
    ).json()

    second = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "limit": 1,
            "offset": 1
        },
        headers=auth_headers
    ).json()

    assert (
        first["objects"][0]["object_id"]
        !=
        second["objects"][0]["object_id"]
    )


def test_search_offset_beyond_results(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "offset": 100
        },
        headers=auth_headers
    )

    result = response.json()

    assert response.status_code == 200
    assert result["total_matches"] == 2
    assert result["returned_matches"] == 0
    assert result["objects"] == []
    assert result["has_more"] is False


def test_search_pagination_excludes_hidden_objects(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={
            "q": "channel",
            "limit": 200
        },
        headers=auth_headers
    )

    result = response.json()

    assert response.status_code == 200
    assert result["total_matches"] == 2

    assert {
        obj["external_id"]
        for obj in result["objects"]
    } == {"100001", "100002"}

@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "   "},
        {"q": "a" * 201},
        {"q": "channel", "limit": 0},
        {"q": "channel", "limit": 201},
        {"q": "channel", "limit": -1},
        {"q": "channel", "offset": -1},
        {"q": "channel", "object_type": "invalid"},
        {"q": "channel", "platform": "invalid"},
        {"q": "channel", "limit": "invalid"},
        {"q": "channel", "offset": "invalid"}
    ]
)
def test_search_invalid_parameters(
    api_client,
    auth_headers,
    query_engine,
    params
):

    response = api_client.get(
        "/ontology/search",
        params=params,
        headers=auth_headers
    )

    assert response.status_code == 422

def test_search_empty_reporting_scope(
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
        "/ontology/search",
        params={"q": "discord"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_matches"] == 0
    assert result["objects"] == []


def test_search_engine_unavailable(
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
        "/ontology/search",
        params={"q": "discord"},
        headers=auth_headers
    )

    assert response.status_code == 503


def test_search_whitespace_normalization(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/search",
        params={"q": "  channel  "},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["query"] == "channel"
    assert result["total_matches"] == 2

@pytest.fixture
def observation_resolver(
    query_engine,
    monkeypatch
):

    import api

    from ontology.resolver import ObservationResolver

    resolver = ObservationResolver(
        db_path=query_engine.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    monkeypatch.setattr(
        api.app.state,
        "ontology_observation_resolver",
        resolver,
        raising=False
    )

    return resolver

@pytest.mark.parametrize(
    "endpoint",
    [
        "observation-types",
        "observations"
    ]
)
def test_observations_require_authentication(
    api_client,
    query_engine,
    observation_resolver,
    endpoint
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/{endpoint}"
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "observation-types",
        "observations"
    ]
)
def test_observations_hidden_server(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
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
        "observation-types",
        "observations"
    ]
)
def test_observations_hidden_channel(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
    endpoint
):

    channel = find(
        query_engine, "channel", "200001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/{endpoint}",
        headers=auth_headers
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    [
        "observation-types",
        "observations"
    ]
)
def test_observations_missing_object(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
    endpoint
):

    response = api_client.get(
        f"/ontology/objects/nonexistent/{endpoint}",
        headers=auth_headers
    )

    assert response.status_code == 404

@pytest.mark.parametrize(
    "object_type,external_id,expected",
    [
        (
            "server",
            "111111",
            ["message_count", "collection_coverage"]
        ),
        (
            "channel",
            "100001",
            ["message_count"]
        ),
        (
            "platform",
            "discord",
            []
        ),
        (
            "data_source",
            "discord_activity_collector",
            []
        )
    ]
)
def test_available_observation_types(
    api_client,
    auth_headers,
    query_engine,
    object_type,
    external_id,
    expected
):

    obj = find(
        query_engine,
        object_type,
        external_id
    )

    response = api_client.get(
        f"/ontology/objects/{obj.object_id}/observation-types",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["object_id"] == obj.object_id

    assert result["observation_types"] == expected

    if expected:

        assert result["supported_periods"] == [
            "24h", "7d", "30d"
        ]

        assert result["interval"] == "1h"

    else:

        assert result["supported_periods"] == []
        assert result["interval"] is None

@pytest.mark.parametrize(
    "period,expected_hours",
    [
        ("24h", 24),
        ("7d", 168),
        ("30d", 720)
    ]
)
def test_server_activity_series(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
    period,
    expected_hours
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        params={
            "observation_type": "message_count",
            "period": period
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["object_id"] == server.object_id
    assert result["observation_type"] == "message_count"
    assert result["unit"] == "messages"
    assert result["period"] == period
    assert result["interval"] == "1h"

    assert len(result["observations"]) == expected_hours


def test_channel_activity_series(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver
):

    channel = find(
        query_engine, "channel", "100001"
    )

    response = api_client.get(
        f"/ontology/objects/{channel.object_id}/observations",
        params={"period": "24h"},
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["object_id"] == channel.object_id
    assert result["observation_type"] == "message_count"
    assert len(result["observations"]) == 24


def test_server_coverage_series(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        params={
            "observation_type": "collection_coverage",
            "period": "24h"
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["observation_type"] == "collection_coverage"
    assert result["unit"] == "ratio"
    assert len(result["observations"]) == 24

    assert all(
        0 <= item["value"] <= 1
        for item in result["observations"]
    )


def test_default_observation_parameters(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["period"] == "7d"
    assert result["observation_type"] == "message_count"
    assert len(result["observations"]) == 168

def test_observation_values_and_quality(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver
):

    from datetime import datetime, timezone, timedelta

    hour = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0
    ) - timedelta(hours=2)

    timestamp = hour.isoformat()

    with sqlite3.connect(query_engine.db_path) as db:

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
            timestamp,
            125
        ))

        db.execute("""
            INSERT INTO collection_coverage (
                guild_id,
                hour,
                heartbeat_count
            )
            VALUES (?, ?, ?)
        """, (
            "111111",
            timestamp,
            60
        ))

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        params={"period": "24h"},
        headers=auth_headers
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    observation = next(
        item
        for item in observations
        if datetime.fromisoformat(
            item["timestamp"].replace("Z", "+00:00")
        ) == hour
    )

    assert observation["value"] == 125
    assert observation["coverage"] == 1.0
    assert observation["quality"] == "reliable"


def test_unknown_activity_preserves_null_values(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        params={"period": "24h"},
        headers=auth_headers
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    assert all(
        item["value"] is None
        and item["quality"] == "unknown"
        and item["coverage"] == 0
        for item in observations
    )

@pytest.mark.parametrize(
    "object_type,external_id,observation_type",
    [
        (
            "channel",
            "100001",
            "collection_coverage"
        ),
        (
            "platform",
            "discord",
            "message_count"
        ),
        (
            "data_source",
            "discord_activity_collector",
            "message_count"
        )
    ]
)
def test_unsupported_observations(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
    object_type,
    external_id,
    observation_type
):

    obj = find(
        query_engine,
        object_type,
        external_id
    )

    response = api_client.get(
        f"/ontology/objects/{obj.object_id}/observations",
        params={
            "observation_type": observation_type
        },
        headers=auth_headers
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"period": "1h"},
        {"period": "90d"},
        {"period": "invalid"},
        {"observation_type": "invalid"}
    ]
)
def test_invalid_observation_parameters(
    api_client,
    auth_headers,
    query_engine,
    observation_resolver,
    params
):

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        params=params,
        headers=auth_headers
    )

    assert response.status_code == 422

def test_observation_resolver_unavailable(
    api_client,
    auth_headers,
    query_engine,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api.app.state,
        "ontology_observation_resolver",
        None,
        raising=False
    )

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        headers=auth_headers
    )

    assert response.status_code == 503


def test_observation_resolver_independent_authorization(
    api_client,
    auth_headers,
    query_engine,
    monkeypatch
):

    import api

    from ontology.resolver import ObservationResolver

    restricted = ObservationResolver(
        db_path=query_engine.db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds=set()
    )

    monkeypatch.setattr(
        api.app.state,
        "ontology_observation_resolver",
        restricted,
        raising=False
    )

    server = find(
        query_engine, "server", "111111"
    )

    response = api_client.get(
        f"/ontology/objects/{server.object_id}/observations",
        headers=auth_headers
    )

    assert response.status_code == 404

@pytest.mark.asyncio
async def test_lifespan_creates_observation_resolver(
    test_db,
    monkeypatch
):

    import asyncio
    import api

    from ontology.resolver import ObservationResolver

    async def idle_maintenance():

        await asyncio.Event().wait()

    async def idle_synchronization(self):

        await asyncio.Event().wait()

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    monkeypatch.setattr(
        api.OntologyService,
        "run",
        idle_synchronization
    )

    async with api.lifespan(api.app):

        resolver = (
            api.app.state.ontology_observation_resolver
        )

        assert isinstance(
            resolver,
            ObservationResolver
        )

        assert resolver.db_path == test_db

@pytest.mark.parametrize(
    "endpoint",
    [
        "list",
        "object",
        "children",
        "parent",
        "descendants",
        "search"
    ]
)
def test_api_private_metadata_not_exposed(
    api_client,
    auth_headers,
    query_engine,
    endpoint
):

    server = find(
        query_engine, "server", "111111"
    )

    platform = find(
        query_engine, "platform", "discord"
    )

    channel = find(
        query_engine, "channel", "100001"
    )

    server.properties["internal_secret"] = (
        "synthetic-private-value"
    )

    query_engine.repository.upsert_object(server)

    paths = {
        "list": "/ontology/objects",
        "object": (
            f"/ontology/objects/{server.object_id}"
        ),
        "children": (
            f"/ontology/objects/{platform.object_id}/children"
        ),
        "parent": (
            f"/ontology/objects/{channel.object_id}/parent"
        ),
        "descendants": (
            f"/ontology/objects/{platform.object_id}/descendants"
        ),
        "search": "/ontology/search?q=111111"
    }

    response = api_client.get(
        paths[endpoint],
        headers=auth_headers
    )

    assert response.status_code == 200

    assert "internal_secret" not in response.text

    assert "synthetic-private-value" not in response.text

    result = response.json()

    if endpoint == "object":

        objects = [result]

    elif endpoint == "parent":

        objects = [result["parent"]]

    elif endpoint == "children":

        objects = result["children"]

    elif endpoint == "descendants":

        objects = result["descendants"]

    else:

        objects = result["objects"]

    returned_server = next(
        obj
        for obj in objects
        if obj["object_id"] == server.object_id
    )

    assert returned_server["properties"] == {
        "collection_enabled": True,
        "reporting_enabled": True
    }

@pytest.mark.parametrize(
    "endpoint,total_key,returned_key,items_key,expected",
    [
        (
            "objects",
            "total_objects",
            "returned_objects",
            "objects",
            5
        ),
        (
            "children",
            "total_children",
            "returned_children",
            "children",
            2
        ),
        (
            "descendants",
            "total_descendants",
            "returned_descendants",
            "descendants",
            4
        )
    ]
)
def test_api_pagination(
    api_client,
    auth_headers,
    query_engine,
    endpoint,
    total_key,
    returned_key,
    items_key,
    expected
):

    platform = find(
        query_engine, "platform", "discord"
    )

    if endpoint == "objects":

        path = "/ontology/objects"

    else:

        path = (
            f"/ontology/objects/"
            f"{platform.object_id}/{endpoint}"
        )

    first_response = api_client.get(
        path,
        params={"limit": 1, "offset": 0},
        headers=auth_headers
    )

    second_response = api_client.get(
        path,
        params={"limit": 1, "offset": 1},
        headers=auth_headers
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first = first_response.json()
    second = second_response.json()

    assert first[total_key] == expected
    assert second[total_key] == expected

    assert first[returned_key] == 1
    assert second[returned_key] == 1

    assert first["has_more"] is True

    assert (
        first[items_key][0]["object_id"]
        != second[items_key][0]["object_id"]
    )

@pytest.mark.parametrize(
    "endpoint",
    ["objects", "children", "descendants"]
)
@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 201},
        {"offset": -1}
    ]
)
def test_api_invalid_pagination(
    api_client,
    auth_headers,
    query_engine,
    endpoint,
    params
):

    platform = find(
        query_engine, "platform", "discord"
    )

    if endpoint == "objects":

        path = "/ontology/objects"

    else:

        path = (
            f"/ontology/objects/"
            f"{platform.object_id}/{endpoint}"
        )

    response = api_client.get(
        path,
        params=params,
        headers=auth_headers
    )

    assert response.status_code == 422

def test_api_pagination_excludes_hidden_objects(
    api_client,
    auth_headers,
    query_engine
):

    response = api_client.get(
        "/ontology/objects",
        params={
            "object_type": "server",
            "limit": 1
        },
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_objects"] == 1
    assert result["returned_objects"] == 1
    assert result["has_more"] is False

    assert result["objects"][0]["external_id"] == (
        "111111"
    )

@pytest.mark.parametrize(
    "endpoint",
    [
        "list",
        "object",
        "children",
        "parent",
        "descendants",
        "search"
    ]
)
def test_api_dynamic_authorization_metadata(
    api_client,
    auth_headers,
    query_engine,
    endpoint
):

    server = find(
        query_engine, "server", "111111"
    )

    platform = find(
        query_engine, "platform", "discord"
    )

    channel = find(
        query_engine, "channel", "100001"
    )

    server.properties = {
        "collection_enabled": False,
        "reporting_enabled": False
    }

    query_engine.repository.upsert_object(server)

    paths = {
        "list": "/ontology/objects",
        "object": (
            f"/ontology/objects/{server.object_id}"
        ),
        "children": (
            f"/ontology/objects/{platform.object_id}/children"
        ),
        "parent": (
            f"/ontology/objects/{channel.object_id}/parent"
        ),
        "descendants": (
            f"/ontology/objects/{platform.object_id}/descendants"
        ),
        "search": "/ontology/search?q=111111"
    }

    response = api_client.get(
        paths[endpoint],
        headers=auth_headers
    )

    assert response.status_code == 200

    result = response.json()

    if endpoint == "object":

        objects = [result]

    elif endpoint == "parent":

        objects = [result["parent"]]

    elif endpoint == "children":

        objects = result["children"]

    elif endpoint == "descendants":

        objects = result["descendants"]

    else:

        objects = result["objects"]

    returned_server = next(
        obj
        for obj in objects
        if obj["object_id"] == server.object_id
    )

    assert returned_server["properties"] == {
        "collection_enabled": True,
        "reporting_enabled": True
    }

    stored_server = query_engine.repository.get_object(
        server.object_id
    )

    assert stored_server.properties == {
        "collection_enabled": False,
        "reporting_enabled": False
    }
