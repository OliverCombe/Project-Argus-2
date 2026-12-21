import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import activity_anomalies as a
import activity_baseline as b


def model(values):
    return b.baseline([None] * (b.LOOKBACK - len(values)) + values)


@pytest.mark.parametrize(
    "count,expected",
    [
        (0, "NORMAL"),
        (1, "NORMAL"),
        (4, "NORMAL"),
        (5, "ELEVATED"),
        (9, "ELEVATED"),
        (10, "ANOMALOUS"),
    ],
)
def test_quiet(count, expected):
    assert a.classify(model([0] * 20), count)[0] == expected


def test_sparse():
    m = model([0] * 16 + [1, 4, 7, 8])
    assert a.thresholds(m)[:2] == (15, 30)
    assert a.classify(m, 8)[0] == "NORMAL"


def test_flat_nonzero():
    assert a.thresholds(model([70] * 24))[:2] == (75, 80)


@pytest.mark.parametrize(
    "count,expected",
    [
        (0, "NORMAL"),
        (18, "NORMAL"),
        (19, "ELEVATED"),
        (27, "ELEVATED"),
        (28, "ANOMALOUS"),
    ],
)
def test_spread(count, expected):
    assert a.classify(model([8, 10, 12] * 8), count)[0] == expected


@pytest.mark.parametrize("bad", [-1, True, "0", 2.5])
def test_invalid(bad):
    with pytest.raises(ValueError):
        a.classify(None, bad)


def test_no_data():
    status, why = a.classify(None, None)
    assert status == "INSUFFICIENT_DATA" and "target" in why and "history" in why
    assert a.classify(model([0] * 20), None)[0] == "INSUFFICIENT_DATA"
    assert a.classify(None, 10000)[0] == "INSUFFICIENT_DATA"


def test_shifted_history(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "REPORTING_GUILDS", {1})
    monkeypatch.setattr(b, "is_reporting_guild", lambda g: g == 1)
    now = datetime(2026, 12, 21, 5, tzinfo=timezone.utc)
    path = tmp_path / "test.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute(
            "CREATE TABLE discord_activity(guild_id TEXT,hour TEXT,message_count INTEGER)"
        )
        db.execute(
            "CREATE TABLE collection_coverage(guild_id TEXT,hour TEXT,heartbeat_count INTEGER)"
        )
        for i in range(1, 21):
            stamp = (now - timedelta(hours=i)).isoformat()
            db.execute("INSERT INTO collection_coverage VALUES ('1',?,60)", (stamp,))
            if i == 1:
                db.execute("INSERT INTO discord_activity VALUES ('1',?,1000)", (stamp,))
        assert a.classify(*b.report(path, now)[1][0])[0] == "INSUFFICIENT_DATA"
        db.execute(
            "INSERT INTO collection_coverage VALUES ('1',?,60)",
            ((now - timedelta(hours=25)).isoformat(),),
        )
        assert a.classify(*b.report(path, now)[1][0])[0] == "ANOMALOUS"


def test_error(monkeypatch, tmp_path):
    monkeypatch.setattr(a, "DB_PATH", tmp_path / "absent.db")
    assert a.main() == 2
