import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import api
from tests.test_api import make_batch

NOW = datetime(2026, 1, 1, 0, 57, tzinfo=timezone.utc)
HOUR = NOW.replace(minute=0)
AGE = timedelta(days=api.MAX_BATCH_AGE_DAYS)
CREATED_TEXT = NOW.isoformat()
HOUR_TEXT = HOUR.isoformat()
TICK = timedelta(microseconds=1)


@pytest.fixture
def submit(monkeypatch, api_client, ingestion_headers, test_db):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    monkeypatch.setattr(api, "datetime", Clock)

    def post(
        created=CREATED_TEXT,
        hour=HOUR_TEXT,
        expected_hour=HOUR_TEXT,
        first_hour=None
    ):
        body = make_batch()
        body["created_at"] = created
        body["events"][0]["hour"] = (
            first_hour
            if first_hour is not None
            else (HOUR - AGE).isoformat()
        )
        body["events"].append(dict(body["events"][0], channel_id="200", hour=hour))
        response = api_client.post(
            "/discord/activity/batch", headers=ingestion_headers, json=body
        )
        with sqlite3.connect(test_db) as db:
            if response.status_code == 200:
                assert db.execute(
                    "SELECT hour FROM discord_activity WHERE channel_id='200'"
                ).fetchone() == (expected_hour,)
            else:
                for table in ("discord_activity", "processed_batches"):
                    assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (
                        0,
                    )
        return response.status_code

    return post


@pytest.mark.parametrize("field", ["created", "hour"])
@pytest.mark.parametrize(
    "value",
    [
        int(HOUR.timestamp()),
        str(int(HOUR.timestamp())),
        "2026-01-01T00:00:00",
        "2026-01-01",
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:00:00-01:00",
        "2026-01-01T00:00:00.0000001Z",
        "2026-01-01T00:00:00+00:60",
    ],
)
def test_invalid_timestamp(submit, field, value):
    assert submit(**{field: value}) == 422


@pytest.mark.parametrize(
    "hour",
    [
        "2026-01-01T00:01:00Z",
        "2026-01-01T00:00:01Z",
        "2026-01-01T00:00:00.000001Z",
        "2026-01-01T05:00:00+05:30",
        "2026-01-01T01:00:00Z",
    ],
)
def test_invalid_bucket(submit, hour):
    assert submit(hour=hour) == 422


def test_offsets_and_creation_order(submit):
    assert submit(created="2025-12-31T23:59:59.999999Z") == 422
    assert (
        submit(created="2025-12-31T19:00:00-05:00", hour="2026-01-01T05:30:00+05:30")
        == 200
    )


def test_expiration_boundary(submit):

    oldest = (HOUR - AGE).isoformat()

    expired = (
        HOUR - AGE - timedelta(hours=1)
    ).isoformat()

    # Batch creation timestamp exceeds retention.
    assert submit(
        created=(NOW - AGE - TICK).isoformat()
    ) == 410

    # Both activity records have expired.
    assert submit(
        hour=expired,
        first_hour=expired
    ) == 410

    # Both records are exactly at the permitted boundary.
    assert submit(
        created=(NOW - AGE).isoformat(),
        hour=oldest,
        expected_hour=oldest
    ) == 200


def test_clock_skew_boundary(submit):
    limit = NOW + timedelta(minutes=5)
    assert submit(created=(limit + TICK).isoformat()) == 422
    assert submit(created=limit.isoformat(), hour="2026-01-01T00:00:00Z") == 200
