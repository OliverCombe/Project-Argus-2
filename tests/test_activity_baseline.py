import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import activity_baseline as b

NOW = datetime(2026, 12, 21, 0, 45, tzinfo=timezone.utc)


def recent(values):
    return [None] * (b.LOOKBACK - len(values)) + values


@pytest.mark.parametrize(
    "days,n,ready", [(28, 23, True), (28, 22, False), (14, 12, True), (14, 11, False)]
)
def test_same_hour(days, n, ready):
    values = [None] * b.LOOKBACK
    for i in range(n):
        values[-days * 24 + 24 * i] = 3
    model = b.baseline(values)
    if ready:
        assert model["slots"] == days and model["mean"] == 3
    else:
        assert model is None


@pytest.mark.parametrize("n,size", [(19, None), (20, 24), (134, 24), (135, 168)])
def test_window(n, size):
    model = b.baseline(recent([0] * n))
    assert (model["slots"] if model else None) == size


def test_sparse():
    model = b.baseline(recent([0] * 16 + [1, 4, 7, 8]))
    assert model["frequency"] == 0.2 and model["intensity"] == 5
    assert model["mean"] == 1 and model["mad"] == 0


def test_quiet():
    model = b.baseline([0] * b.LOOKBACK)
    assert model["intensity"] is None and model["frequency"] == 0


def test_priority():
    values = [500] * b.LOOKBACK
    values[::24] = [1] * 28
    assert b.baseline(values)["mean"] == 1


def test_missing_target(capsys):
    b.display(1, b.baseline([0] * b.LOOKBACK), None)
    out = capsys.readouterr().out
    assert "unavailable" in out and "Difference" not in out


def test_wrong_length():
    with pytest.raises(ValueError):
        b.baseline([0] * 24)


def test_database(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "REPORTING_GUILDS", {2, 1})
    monkeypatch.setattr(b, "is_reporting_guild", lambda g: g in (1, 2))
    path = tmp_path / "sample.db"
    end = NOW.replace(minute=0)
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute(
            "CREATE TABLE discord_activity(guild_id TEXT,hour TEXT,message_count INTEGER)"
        )
        db.execute(
            "CREATE TABLE collection_coverage(guild_id TEXT,hour TEXT,heartbeat_count INTEGER)"
        )
        for i in range(26):
            stamp = (end - timedelta(hours=i)).isoformat()
            db.execute(
                "INSERT INTO discord_activity VALUES ('1',?,?)",
                (stamp, 1000 if i < 2 else 3),
            )
            db.execute("INSERT INTO collection_coverage VALUES ('1',?,60)", (stamp,))
        before = path.read_bytes()
        target, [(model, actual), other] = b.report(path, NOW)
        assert before == path.read_bytes()
        assert target == end - timedelta(hours=1)
        assert actual == 1000 and model["mean"] == 3 and other == (None, None)
        db.execute(
            "UPDATE discord_activity SET message_count=0 WHERE hour=?",
            (target.isoformat(),),
        )
        assert b.report(path, NOW)[1][0] == (model, 0)
        monkeypatch.setattr(b, "REPORTING_GUILDS", {3})
        with pytest.raises(ValueError):
            b.report(path, NOW)


def test_missing_database(tmp_path):
    path = tmp_path / "absent.db"
    with pytest.raises(ValueError):
        b.report(path, NOW)
    assert not path.exists()
