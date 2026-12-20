import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from config import MAX_BATCH_AGE_DAYS

URL = "/discord/activity/batch"


@pytest.fixture
def mixed():
    now = datetime.now(timezone.utc)
    hour = now.replace(minute=0, second=0, microsecond=0)
    old = hour - timedelta(days=MAX_BATCH_AGE_DAYS + 1)
    return {
        "batch_id": str(uuid4()), "created_at": now.isoformat(),
        "events": [
            {"guild_id": "111111", "channel_id": "100",
             "hour": t.isoformat(), "message_count": n}
            for t, n in [(old, 3), (hour, 5)]
        ],
    }


@pytest.mark.parametrize("reverse", [True, False])
def test_retry(api_client, ingestion_headers, mixed, reverse, test_db):
    if reverse:
        mixed["events"].reverse()
    result = api_client.post(URL, json=mixed, headers=ingestion_headers)
    assert result.json() == {
        "status": "recorded", "records": 1, "messages": 5,
        "expired_records": 1, "expired_messages": 3,
    }
    mixed["events"].reverse()
    retry = api_client.post(URL, json=mixed, headers=ingestion_headers)
    assert retry.json()["status"] == "already_processed"
    with sqlite3.connect(test_db) as db:
        assert db.execute("SELECT message_count FROM discord_activity").fetchall() == [(5,)]


def test_expired_change_conflicts(api_client, ingestion_headers, mixed):
    assert api_client.post(URL, json=mixed, headers=ingestion_headers).status_code == 200
    mixed["events"][0]["message_count"] += 1
    assert api_client.post(URL, json=mixed, headers=ingestion_headers).status_code == 409


@pytest.mark.parametrize("case,expected", [
    ("all_old", 410), ("hidden", 403), ("future", 422), ("duplicate", 422)
])
def test_rejection(api_client, ingestion_headers, mixed, test_db, case, expected):
    events = mixed["events"]
    if case == "all_old":
        events.pop()
    elif case == "hidden":
        events[0]["guild_id"] = "999999"
    elif case == "future":
        events[1]["hour"] = "2099-01-01T00:00:00+00:00"
    else:
        events.append(events[1].copy())
    assert api_client.post(URL, json=mixed, headers=ingestion_headers).status_code == expected
    with sqlite3.connect(test_db) as db:
        assert not db.execute("SELECT 1 FROM processed_batches").fetchone()
        assert not db.execute("SELECT 1 FROM discord_activity").fetchone()
