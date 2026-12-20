import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import verify_delivery as delivery

NOW = datetime(2026, 1, 1, 12, 3, tzinfo=timezone.utc)


@pytest.fixture
def queue(tmp_path, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    monkeypatch.setattr(delivery, "datetime", Clock)
    path = tmp_path / "queue.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("CREATE TABLE queued_activity(hour TEXT, message_count INTEGER)")
        db.execute("CREATE TABLE pending_batches(batch_id TEXT, created_at TEXT, payload TEXT)")
        yield path, db


def insert(db, seconds, amount=5):
    stamp = (NOW - timedelta(seconds=seconds)).isoformat()
    body = {"batch_id": str(seconds), "created_at": stamp, "events": [{"message_count": amount}]}
    db.execute("INSERT INTO pending_batches VALUES (?, ?, ?)", (str(seconds), stamp, json.dumps(body)))


def test_missing(tmp_path):
    path = tmp_path / "absent.db"
    assert delivery.check(path) == 2
    assert not path.exists()


def test_empty(queue):
    assert delivery.check(queue[0]) == 0


@pytest.mark.parametrize("seconds,status", [(-1, 2), (0, 0), (179, 0), (180, 1), (900, 1)])
def test_pending(queue, seconds, status):
    path, db = queue
    insert(db, seconds)
    assert delivery.check(path) == status


@pytest.mark.parametrize("hour,status", [(11, 1), (12, 0), (13, 2)])
def test_bucket(queue, hour, status):
    path, db = queue
    stamp = NOW.replace(hour=hour, minute=0).isoformat()
    db.execute("INSERT INTO queued_activity VALUES (?, 3)", (stamp,))
    assert delivery.check(path) == status


@pytest.mark.parametrize("amount", [True, 0, -1, "5", None])
def test_invalid_count(queue, amount):
    path, db = queue
    insert(db, 30, amount)
    assert delivery.check(path) == 2


def test_invalid_payload(queue, capsys):
    path, db = queue
    insert(db, 20)
    db.execute("UPDATE pending_batches SET payload='private text'")
    assert delivery.check(path) == 2
    assert "private text" not in capsys.readouterr().out


def test_mixed_snapshot(queue):
    path, db = queue
    db.execute("INSERT INTO queued_activity VALUES (?, 3)", (NOW.replace(minute=0).isoformat(),))
    insert(db, 300)
    insert(db, 10, 7)
    before = path.read_bytes()
    assert delivery.inspect_queue(path) == (3, 2, 12, timedelta(), timedelta(seconds=300))
    assert path.read_bytes() == before
