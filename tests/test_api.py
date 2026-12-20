import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4


def make_batch(guild_id="111111", count=5):

    now = datetime.now(timezone.utc)

    return {
        "batch_id": str(uuid4()),
        "created_at": now.isoformat(),
        "events": [
            {
                "guild_id": guild_id,
                "channel_id": "100",
                "hour": now.replace(
                    minute=0,
                    second=0,
                    microsecond=0
                ).isoformat(),
                "message_count": count
            }
        ]
    }


def test_root(api_client):

    response = api_client.get("/")

    assert response.status_code == 200


def test_missing_api_key(api_client):

    response = api_client.get("/statistics")

    assert response.status_code == 401


def test_invalid_api_key(api_client):

    response = api_client.get(
        "/statistics",
        headers={"x-api-key": "incorrect"}
    )

    assert response.status_code == 401


def test_valid_api_key(api_client, auth_headers):

    response = api_client.get(
        "/statistics",
        headers=auth_headers
    )

    assert response.status_code == 200


def test_unauthorized_guild(api_client, local_headers):

    response = api_client.get(
        "/discord/activity/999999",
        headers=local_headers
    )

    assert response.status_code == 403


def test_batch_ingestion(api_client, ingestion_headers):

    response = api_client.post(
        "/discord/activity/batch",
        json=make_batch(),
        headers=ingestion_headers
    )

    assert response.status_code == 200
    assert response.json()["status"] == "recorded"


def test_batch_deduplication(api_client, ingestion_headers, local_headers):

    batch = make_batch()

    first = api_client.post(
        "/discord/activity/batch",
        json=batch,
        headers=ingestion_headers
    )

    second = api_client.post(
        "/discord/activity/batch",
        json=batch,
        headers=ingestion_headers
    )

    assert first.json()["status"] == "recorded"

    assert second.json()["status"] == (
        "already_processed"
    )

    activity = api_client.get(
        "/discord/activity/111111",
        headers=local_headers
    )

    assert activity.json()["total_messages"] == 5


def test_guild_isolation(api_client, ingestion_headers, local_headers):

    for guild_id, count in (
        ("111111", 5),
        ("222222", 10)
    ):

        response = api_client.post(
            "/discord/activity/batch",
            json=make_batch(guild_id, count),
            headers=ingestion_headers
        )

        assert response.status_code == 200

    first = api_client.get(
        "/discord/activity/111111",
        headers=local_headers
    )

    second = api_client.get(
        "/discord/activity/222222",
        headers=local_headers
    )

    assert first.json()["total_messages"] == 5
    assert second.json()["total_messages"] == 10


def test_expired_batch(api_client, ingestion_headers):

    from config import MAX_BATCH_AGE_DAYS

    batch = make_batch()

    batch["created_at"] = (
        datetime.now(timezone.utc)
        - timedelta(days=MAX_BATCH_AGE_DAYS + 1)
    ).isoformat()

    response = api_client.post(
        "/discord/activity/batch",
        json=batch,
        headers=ingestion_headers
    )

    assert response.status_code == 410


def test_future_batch(api_client, ingestion_headers):

    batch = make_batch()

    batch["created_at"] = (
        datetime.now(timezone.utc)
        + timedelta(days=1)
    ).isoformat()

    response = api_client.post(
        "/discord/activity/batch",
        json=batch,
        headers=ingestion_headers
    )

    assert response.status_code == 422


def test_heartbeat(api_client, ingestion_headers, test_db):

    response = api_client.post(
        "/discord/heartbeat",
        json={"guild_id": "111111"},
        headers=ingestion_headers
    )

    assert response.status_code == 200

    with sqlite3.connect(test_db) as db:

        count = db.execute("""
            SELECT COUNT(*)
            FROM collection_heartbeats
        """).fetchone()[0]

    assert count == 1


def test_unknown_coverage(api_client, local_headers):

    response = api_client.get(
        "/discord/trends/111111?period=24h",
        headers=local_headers
    )

    assert response.status_code == 200

    timeline = response.json()["timeline"]

    assert len(timeline) == 24

    assert all(
        item["quality"] == "unknown"
        for item in timeline
    )

def test_database_health(api_client, admin_headers):

    response = api_client.get(
        "/system/database",
        headers=admin_headers
    )

    assert response.status_code == 200

    result = response.json()

    assert result["integrity"] == "ok"

    assert set(result["tables"]) == {
        "events",
        "discord_activity",
        "processed_batches",
        "collection_coverage",
        "maintenance_log",
        "collection_heartbeats",
        "ontology_objects",
        "ontology_relationships",
    }

    assert all(
        count == 0
        for count in result["tables"].values()
    )
