import json
import sqlite3

import pytest

from security.body_limits import BATCH_LIMIT, LIMITS, SMALL_LIMIT, TelemetryBodyLimit
from tests.test_api import make_batch


@pytest.mark.parametrize("path", list(LIMITS))
@pytest.mark.parametrize("extra", [0, 1])
def test_boundary(api_client, ingestion_headers, path, extra):
    payload = {
        "/discord/activity/batch": make_batch(),
        "/events": {"source": "simulation", "event_type": "session_duration", "value": 1},
        "/discord/heartbeat": {"guild_id": "111111"},
    }[path]
    body = json.dumps(payload).encode().ljust(LIMITS[path] + extra)
    response = api_client.post(
        path, content=body, headers={**ingestion_headers, "content-type": "application/json"}
    )
    assert response.status_code == (413 if extra else 200)


@pytest.mark.parametrize("count", [5000, 5001])
def test_bot_capacity(api_client, ingestion_headers, count):
    batch = make_batch(count=1_000_000)
    batch["events"] = [
        dict(batch["events"][0], channel_id=str(10**19 + i)) for i in range(count)
    ]
    assert len(json.dumps(batch).encode()) < BATCH_LIMIT
    response = api_client.post("/discord/activity/batch", headers=ingestion_headers, json=batch)
    assert response.status_code == (200 if count == 5000 else 422)


@pytest.mark.parametrize("lengths,chunks,expected", [
    ([], [b"hello", b"world"], 200),
    ([b"10"], [b"hello", b"world"], 200),
    ([b"1"], [b"xx"], 400),
    ([b"3"], [b"xx"], 400),
    ([b"-1"], [], 400),
    ([b"0", b"0"], [], 400),
    ([b"9" * 5000], [], 413),
    ([], [b"x" * SMALL_LIMIT, b"y"], 413),
    ([b"1"], [b"x" * SMALL_LIMIT, b"y"], 413),
])
async def test_stream(lengths, chunks, expected):
    sent = []
    pending = list(chunks)

    async def receive():
        return {"type": "http.request", "body": pending.pop(0), "more_body": bool(pending)}

    async def send(message):
        sent.append(message)

    async def app(scope, read, write):
        assert expected == 200
        assert (await read())["body"] == b"helloworld"
        await write({"status": 200})

    scope = {"type": "http", "method": "POST", "path": "/events",
             "headers": [(b"content-length", length) for length in lengths]}
    await TelemetryBodyLimit(app)(scope, receive, send)
    assert sent[0]["status"] == expected


def test_no_write(api_client, ingestion_headers, test_db):
    payload = json.dumps(make_batch()).encode().ljust(BATCH_LIMIT + 1)
    result = api_client.post("/discord/activity/batch", content=payload, headers=ingestion_headers)
    assert result.status_code == 413
    with sqlite3.connect(test_db) as db:
        for table in ("processed_batches", "discord_activity"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (0,)
