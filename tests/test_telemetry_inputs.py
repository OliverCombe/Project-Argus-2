import sqlite3

import pytest

from tests.test_api import make_batch

BATCH = "/discord/activity/batch"


@pytest.mark.parametrize("field,value", [
    ("message_count", v) for v in (True, False, 1.0, "1", 0, -1, 1000001, None)
] + [
    ("channel_id", v) for v in (
        "", " ", "0", "01", "+1", "1_0", "１２", "12\n", "abc", 10, str(2**64)
    )
] + [("unexpected", "secret-marker")])
def test_invalid_second_event(api_client, ingestion_headers, test_db, field, value):
    body = make_batch()
    item = dict(body["events"][0], channel_id="200")
    item[field] = value
    body["events"].append(item)
    response = api_client.post(BATCH, headers=ingestion_headers, json=body)
    assert response.status_code == 422
    assert "secret-marker" not in response.text
    with sqlite3.connect(test_db) as db:
        assert db.execute("SELECT COUNT(*) FROM discord_activity").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM processed_batches").fetchone() == (0,)


@pytest.mark.parametrize("count", [1, 1000000])
def test_valid_limits(api_client, ingestion_headers, count):
    body = make_batch(count=count)
    body["events"][0]["channel_id"] = str(2**64 - 1)
    response = api_client.post(BATCH, headers=ingestion_headers, json=body)
    assert response.status_code == 200
    assert response.json()["messages"] == count


@pytest.mark.parametrize("endpoint", [BATCH, "/discord/heartbeat", "/events"])
def test_unknown_fields(api_client, ingestion_headers, endpoint):
    body = {
        BATCH: make_batch(),
        "/discord/heartbeat": {"guild_id": "111111"},
        "/events": {"source": "simulation", "event_type": "session_duration", "value": 1},
    }[endpoint]
    body["extra"] = "secret-marker"
    response = api_client.post(endpoint, headers=ingestion_headers, json=body)
    assert response.status_code == 422
    assert "secret-marker" not in response.text


@pytest.mark.parametrize("value,status", [
    (True, 422), ("1", 422), (None, 422), (-1, 422), (10**12 + 1, 422),
    (0, 200), (1.5, 200), (10**12, 200),
])
def test_numeric_values(api_client, ingestion_headers, value, status):
    body = {"source": "simulation", "event_type": "session_duration", "value": value}
    response = api_client.post("/events", headers=ingestion_headers, json=body)
    assert response.status_code == status


@pytest.mark.parametrize("pending", [False, True])
@pytest.mark.parametrize("channel", ["100", "0100"])
def test_queue_preflight(queue, pending, channel):
    from verify_telemetry import check

    queue.record("111111", channel)
    if pending:
        queue.prepare_batch()
    before = queue.get_queue_statistics()
    expected = (0, 0) if channel == "100" else ((0, 1) if pending else (1, 0))
    assert check(queue.db_path) == expected
    assert queue.get_queue_statistics() == before
