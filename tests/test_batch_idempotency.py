import sqlite3
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from tests.test_api import make_batch


@pytest.fixture
def submit(api_client, ingestion_headers):
    def post(body):
        return api_client.post(
            "/discord/activity/batch", headers=ingestion_headers, json=body
        )

    return post


def totals(path):
    with sqlite3.connect(path) as db:
        return db.execute("""
            SELECT (SELECT COUNT(*) FROM processed_batches),
                   COALESCE(SUM(message_count), 0) FROM discord_activity
        """).fetchone()


@pytest.mark.parametrize(
    "change", ["message_count", "channel_id", "guild_id", "created_at"]
)
def test_conflicting_retry(submit, test_db, change):
    original = make_batch()
    assert submit(original).status_code == 200
    changed = deepcopy(original)
    if change == "created_at":
        created = datetime.fromisoformat(original["created_at"])
        changed[change] = (created + timedelta(seconds=1)).isoformat()
    else:
        changed["events"][0][change] = {
            "message_count": 9,
            "channel_id": "101",
            "guild_id": "222222",
        }[change]
    assert submit(changed).status_code == 409
    assert submit(original).json()["status"] == "already_processed"
    assert totals(test_db) == (1, 5)


def test_equivalent_replay_and_distinct_id(submit, test_db):
    body = make_batch()
    body["events"].append(dict(body["events"][0], channel_id="101"))
    assert submit(body).status_code == 200
    body["events"].reverse()
    body["created_at"] = body["created_at"].replace("+00:00", "Z")
    offset = timezone(timedelta(hours=3))
    event = body["events"][0]
    event["hour"] = datetime.fromisoformat(event["hour"]).astimezone(offset).isoformat()
    assert submit(body).json()["status"] == "already_processed"
    body["batch_id"] = str(uuid4())
    assert submit(body).json()["status"] == "recorded"
    assert totals(test_db) == (2, 20)


def test_repeated_bucket_is_atomic(submit, test_db):
    body = make_batch()
    body["events"].append(dict(body["events"][0], message_count=2))
    assert submit(body).status_code == 422
    assert totals(test_db) == (0, 0)
    body["events"].pop()
    assert submit(body).json()["status"] == "recorded"


def test_legacy_id(submit, test_db):
    body = make_batch()
    with sqlite3.connect(test_db) as db:
        db.execute(
            "INSERT INTO processed_batches (batch_id) VALUES (?)", (body["batch_id"],)
        )
    assert submit(body).json()["status"] == "already_processed"
    assert totals(test_db) == (1, 0)


def test_concurrent_retries(submit, test_db):
    body = make_batch()
    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = [r.json()["status"] for r in pool.map(submit, [body] * 6)]
    assert statuses.count("recorded") == 1
    assert statuses.count("already_processed") == 5
    assert totals(test_db) == (1, 5)


def test_concurrent_conflict(submit, test_db):
    first = make_batch()
    second = deepcopy(first)
    second["events"][0]["message_count"] = 8
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = [r.status_code for r in pool.map(submit, [first, second])]
    assert sorted(codes) == [200, 409]
    assert totals(test_db) == (1, [5, 8][codes.index(200)])


def test_failed_write_releases_id(submit, test_db):
    body = make_batch()
    body["events"].append(dict(body["events"][0], channel_id="101"))
    with sqlite3.connect(test_db) as db:
        db.execute("""
            CREATE TRIGGER fail_second BEFORE INSERT ON discord_activity
            WHEN NEW.channel_id = '101'
            BEGIN SELECT RAISE(ABORT, 'simulated failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="simulated failure"):
        submit(body)
    assert totals(test_db) == (0, 0)
    with sqlite3.connect(test_db) as db:
        db.execute("DROP TRIGGER fail_second")
    assert submit(body).json()["status"] == "recorded"
    assert totals(test_db) == (1, 10)
