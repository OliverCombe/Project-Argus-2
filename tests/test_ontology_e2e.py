import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import api
from ontology.query import OntologyQueryEngine
from ontology.resolver import ObservationResolver
from ontology.synchronization import OntologySynchronizer


@pytest.fixture
def e2e_client(test_db, monkeypatch):

    hour = (
        datetime.now(timezone.utc)
        .replace(minute=0, second=0, microsecond=0)
        - timedelta(hours=2)
    ).isoformat()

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
            ("111111", "100001", hour, 125),
            ("111111", "100002", hour, 75),
            ("222222", "200001", hour, 500)
        ])

        db.executemany("""
            INSERT INTO collection_coverage (
                guild_id,
                hour,
                heartbeat_count
            )
            VALUES (?, ?, ?)
        """, [
            ("111111", hour, 60),
            ("222222", hour, 60)
        ])

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    allowed = {111111, 222222}
    reporting = {111111}

    async def idle_maintenance():

        await asyncio.Event().wait()

    async def synchronize_once(service):

        await service.synchronize()

        await asyncio.Event().wait()

    def create_query_engine(db_path=None):

        return OntologyQueryEngine(
            db_path=db_path,
            allowed_guilds=allowed,
            reporting_guilds=reporting
        )

    def create_observation_resolver(db_path=None):

        return ObservationResolver(
            db_path=db_path,
            allowed_guilds=allowed,
            reporting_guilds=reporting
        )

    def create_synchronizer(db_path=None):

        return OntologySynchronizer(
            db_path=db_path,
            allowed_guilds=allowed,
            reporting_guilds=reporting
        )

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    monkeypatch.setattr(
        api.OntologyService,
        "run",
        synchronize_once
    )

    monkeypatch.setattr(
        api,
        "OntologyQueryEngine",
        create_query_engine
    )

    monkeypatch.setattr(
        api,
        "ObservationResolver",
        create_observation_resolver
    )

    monkeypatch.setattr(
        "ontology.service.OntologySynchronizer",
        create_synchronizer
    )

    with TestClient(api.app) as client:

        # Explicitly complete synchronization before
        # issuing requests, avoiding startup races.

        service = api.app.state.ontology_service

        client.portal.call(service.synchronize)

        yield {
            "client": client,
            "headers": {
                "x-api-key": "c" * 64
            },
            "hour": hour,
            "db_path": test_db
        }


def get(e2e, path, params=None):

    return e2e["client"].get(
        path,
        headers={"x-api-key": "d" * 64} if path.startswith("/system/") else e2e["headers"],
        params=params
    )


def find_object(e2e, object_type, external_id):

    response = get(
        e2e,
        "/ontology/search",
        {
            "q": external_id,
            "object_type": object_type
        }
    )

    assert response.status_code == 200

    return next(
        obj
        for obj in response.json()["objects"]
        if obj["external_id"] == external_id
    )

def test_e2e_application_operational(e2e_client):

    response = get(e2e_client, "/")

    assert response.status_code == 200

    assert response.json()["status"] == "operational"


def test_e2e_ontology_service_operational(e2e_client):

    response = get(
        e2e_client,
        "/system/ontology"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "operational"
    assert result["successful_runs"] >= 1
    assert result["failed_runs"] == 0


def test_e2e_database_integrity(e2e_client):

    response = get(
        e2e_client,
        "/system/database"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["integrity"] == "ok"

    assert result["tables"]["ontology_objects"] > 0

    assert result["tables"]["ontology_relationships"] > 0


def test_e2e_objects_created(e2e_client):

    response = get(
        e2e_client,
        "/ontology/objects"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_objects"] == 5

    assert result["returned_objects"] == 5

    assert result["has_more"] is False

@pytest.mark.parametrize(
    "path",
    [
        "/ontology/objects",
        "/ontology/search?q=discord",
        "/ontology/objects/unknown",
        "/ontology/objects/unknown/children",
        "/ontology/objects/unknown/parent",
        "/ontology/objects/unknown/descendants",
        "/ontology/objects/unknown/relationships",
        "/ontology/objects/unknown/observation-types",
        "/ontology/objects/unknown/observations",
        "/system/ontology"
    ]
)
def test_e2e_authentication_required(
    e2e_client,
    path
):

    response = e2e_client["client"].get(path)

    assert response.status_code == 401


def test_e2e_invalid_api_key(e2e_client):

    response = e2e_client["client"].get(
        "/ontology/objects",
        headers={
            "x-api-key": "invalid-key"
        }
    )

    assert response.status_code == 401

def test_e2e_collection_only_server_hidden(e2e_client):

    response = get(
        e2e_client,
        "/ontology/search",
        {"q": "222222"}
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 0


def test_e2e_collection_only_channel_hidden(e2e_client):

    response = get(
        e2e_client,
        "/ontology/search",
        {"q": "200001"}
    )

    assert response.status_code == 200

    assert response.json()["total_matches"] == 0


@pytest.mark.parametrize(
    "suffix",
    [
        "",
        "/children",
        "/parent",
        "/descendants",
        "/relationships",
        "/observation-types",
        "/observations"
    ]
)
@pytest.mark.parametrize(
    "kind,external_id", [("server", "222222"), ("channel", "200001")]
)
def test_e2e_hidden_object_indistinguishable(
    kind,
    external_id,
    e2e_client,
    suffix
):

    with sqlite3.connect(e2e_client["db_path"]) as db:

        hidden_id = db.execute("""
            SELECT object_id
            FROM ontology_objects
            WHERE platform = 'discord'
            AND object_type = ?
            AND external_id = ?
        """, (kind, external_id)).fetchone()[0]

    hidden_response = get(
        e2e_client,
        f"/ontology/objects/{hidden_id}{suffix}"
    )

    missing_response = get(
        e2e_client,
        f"/ontology/objects/nonexistent{suffix}"
    )

    assert hidden_response.status_code == 404

    assert missing_response.status_code == 404

    assert hidden_response.json() == (
        missing_response.json()
    )


def test_e2e_pagination_authorized_totals(e2e_client):

    response = get(
        e2e_client,
        "/ontology/objects",
        {
            "object_type": "server",
            "limit": 1
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_objects"] == 1

    assert result["returned_objects"] == 1

    assert result["has_more"] is False

    assert result["objects"][0]["external_id"] == (
        "111111"
    )

def test_e2e_platform_children(e2e_client):

    platform = find_object(
        e2e_client,
        "platform",
        "discord"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{platform['object_id']}/children"
    )

    assert response.status_code == 200

    children = response.json()["children"]

    assert len(children) == 2

    assert {
        obj["external_id"]
        for obj in children
    } == {
        "111111",
        "discord_activity_collector"
    }


def test_e2e_server_children(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}/children"
    )

    assert response.status_code == 200

    children = response.json()["children"]

    assert {
        obj["external_id"]
        for obj in children
    } == {
        "100001",
        "100002"
    }


def test_e2e_channel_parent(e2e_client):

    channel = find_object(
        e2e_client,
        "channel",
        "100001"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{channel['object_id']}/parent"
    )

    assert response.status_code == 200

    assert response.json()["parent"]["external_id"] == (
        "111111"
    )


def test_e2e_platform_descendants(e2e_client):

    platform = find_object(
        e2e_client,
        "platform",
        "discord"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{platform['object_id']}/descendants"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_descendants"] == 4

    assert {
        obj["external_id"]
        for obj in result["descendants"]
    } == {
        "111111",
        "100001",
        "100002",
        "discord_activity_collector"
    }

def test_e2e_server_observation_accuracy(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}/observations",
        {
            "observation_type": "message_count",
            "period": "24h"
        }
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    assert len(observations) == 24

    assert sum(
        observation["value"]
        for observation in observations
        if observation["value"] is not None
    ) == 200


def test_e2e_channel_observation_accuracy(e2e_client):

    channel = find_object(
        e2e_client,
        "channel",
        "100001"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{channel['object_id']}/observations",
        {"period": "24h"}
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    assert sum(
        observation["value"]
        for observation in observations
        if observation["value"] is not None
    ) == 125


def test_e2e_coverage_accuracy(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}/observations",
        {
            "observation_type": "collection_coverage",
            "period": "24h"
        }
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    reliable = [
        observation
        for observation in observations
        if observation["quality"] == "reliable"
    ]

    assert len(reliable) == 1

    assert reliable[0]["value"] == 1.0

    assert reliable[0]["coverage"] == 1.0


def test_e2e_unknown_activity_not_zero(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}/observations",
        {"period": "24h"}
    )

    assert response.status_code == 200

    observations = response.json()["observations"]

    unknown = [
        observation
        for observation in observations
        if observation["quality"] == "unknown"
    ]

    assert len(unknown) == 23

    assert all(
        observation["value"] is None
        for observation in unknown
    )

def test_e2e_private_metadata_excluded(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    repository = (
        api.app.state
        .ontology_query_engine
        .repository
    )

    obj = repository.get_object(
        server["object_id"]
    )

    obj.properties["internal_secret"] = (
        "synthetic-private-value"
    )

    repository.upsert_object(obj)

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}"
    )

    assert response.status_code == 200

    assert "internal_secret" not in response.text

    assert "synthetic-private-value" not in response.text


def test_e2e_dynamic_authorization_metadata(e2e_client):

    server = find_object(
        e2e_client,
        "server",
        "111111"
    )

    repository = (
        api.app.state
        .ontology_query_engine
        .repository
    )

    obj = repository.get_object(
        server["object_id"]
    )

    obj.properties = {
        "collection_enabled": False,
        "reporting_enabled": False
    }

    repository.upsert_object(obj)

    response = get(
        e2e_client,
        f"/ontology/objects/{server['object_id']}"
    )

    assert response.status_code == 200

    assert response.json()["properties"] == {
        "collection_enabled": True,
        "reporting_enabled": True
    }
