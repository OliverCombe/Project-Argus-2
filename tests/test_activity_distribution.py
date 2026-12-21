import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import activity_distribution as d
import compare_activity as c

NOW = datetime(2026, 1, 1, 12, 30, tzinfo=timezone.utc)


def test_known():
    r = d.summarize([0, 1, 2, 3, 4, None])
    assert (r["mean"], r["median"], r["variance"], r["mad"]) == (2, 2, 2, 1)
    assert r["sd"] == pytest.approx(2**0.5)
    assert (r["q1"], r["q3"], r["iqr"], r["p90"], r["p95"]) == (1, 3, 2, 3.6, 3.8)


def test_sparse():
    r = d.summarize([0] * 23 + [120])
    assert r["mean"] == 5 and r["quiet"] == 23
    assert r["mad"] == r["median"] == r["p95"] == 0
    assert r["maximum"] == 120


def test_even():
    r = d.summarize([5, 1, None, 0, 12])
    assert r["median"] == 3 and r["mad"] == 2.5


def test_empty(capsys):
    d.display(1, 24, d.summarize([None] * 24))
    out = capsys.readouterr().out
    assert "No reliable" in out and "Mean" not in out


def test_single(capsys):
    d.display(1, 24, d.summarize([None] * 23 + [0]))
    out = capsys.readouterr().out
    assert "quiet hours 1" in out and "variance" not in out


@pytest.mark.parametrize("bad", [True, -1, 2.5, "3"])
def test_invalid(bad):
    with pytest.raises(ValueError):
        d.summarize([bad])


@pytest.mark.parametrize("size,required", [(24, 20), (168, 135), (720, 576)])
def test_threshold(size, required, capsys):
    for n in (required - 1, required):
        row = d.summarize([0] * n + [None] * (size - n))
        d.display(1, size, row)
        assert ("Limited coverage" in capsys.readouterr().out) == (n < required)
        assert row["sd"] == row["iqr"] == 0


@pytest.mark.parametrize("period", list(d.WINDOWS))
def test_snapshot(tmp_path, monkeypatch, period):
    monkeypatch.setattr(d, "REPORTING_GUILDS", {2, 1})
    monkeypatch.setattr(d, "is_reporting_guild", lambda g: g in (1, 2))
    monkeypatch.setattr(c, "RELIABLE_COVERAGE_THRESHOLD", 0.95)
    path = tmp_path / "test.db"
    size = d.WINDOWS[period]
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute(
            "CREATE TABLE discord_activity(guild_id TEXT,hour TEXT,message_count INTEGER)"
        )
        db.execute(
            "CREATE TABLE collection_coverage(guild_id TEXT,hour TEXT,heartbeat_count INTEGER)"
        )
        for i in (0, 1, 2, size, size + 1):
            stamp = (NOW.replace(minute=0) - timedelta(hours=i)).isoformat()
            db.execute(
                "INSERT INTO collection_coverage VALUES ('1',?,?)",
                (stamp, 56 if i == 2 else 57),
            )
            if i != size:
                for count in (2, 5):
                    db.execute(
                        "INSERT INTO discord_activity VALUES ('1',?,?)", (stamp, count)
                    )
    before = path.read_bytes()
    end, (one, two) = d.report(path, period, NOW)
    assert end == NOW.replace(minute=0)
    assert one["n"] == 2 and one["mean"] == 3.5 and one["quiet"] == 1
    assert two["n"] == 0 and path.read_bytes() == before
    monkeypatch.setattr(d, "REPORTING_GUILDS", {3})
    with pytest.raises(ValueError):
        d.report(path, period, NOW)


def test_missing(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(ValueError):
        d.report(path, "24h", NOW)
    assert not path.exists()
