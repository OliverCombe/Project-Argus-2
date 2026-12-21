import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import activity_patterns as p

START = datetime(2026, 12, 21, tzinfo=timezone.utc)


def test_sparse():
    r = p.group(list(enumerate([0] * 16 + [1, 4, 7, 8] + [None] * 4)), 7)
    assert (r["rate"], r["intensity"], r["mean"]) == (0.2, 5, 1)


@pytest.mark.parametrize("value,rate", [(None, None), (0, 0)])
def test_silence(value, rate):
    r = p.group([(1, value)], 1)
    assert r["rate"] == rate and r["intensity"] is None


@pytest.mark.parametrize("n,ready", [(22, False), (23, True)])
def test_coverage(n, ready):
    assert p.group(list(enumerate([0] * n + [None] * (28 - n))), 7)["ready"] is ready


def test_dates():
    assert not p.group([(1, 5)] * 24, 3)["ready"]


@pytest.mark.parametrize("days,weekly", [(7, False), (28, True)])
def test_windows(days, weekly):
    hours, week = p.profile(START, [1] * (days * 24))
    assert all(r["ready"] for r in hours)
    assert all(r["ready"] == weekly for r in week)
    assert week[0]["dates"] == days // 7


def test_tie(capsys):
    rows = [p.group([(0, x)], 1) for x in (2, 2, 1)]
    p.display(["A", "B", "C"], rows, True)
    assert "A, B" in capsys.readouterr().out


def test_no_false_peak(capsys):
    rows = [p.group([(0, 0)], 1)] * 7
    p.display(p.WEEK, rows, False)
    assert "same mean" in capsys.readouterr().out
    p.display(p.WEEK, rows[:-1] + [p.group([(0, None)], 1)], False)
    assert "withheld" in capsys.readouterr().out


def test_report(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "REPORTING_GUILDS", {2, 1})
    monkeypatch.setattr(p, "is_reporting_guild", lambda g: g in (1, 2))
    path = tmp_path / "activity.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute(
            "CREATE TABLE discord_activity(guild_id TEXT,hour TEXT,message_count INTEGER)"
        )
        db.execute(
            "CREATE TABLE collection_coverage(guild_id TEXT,hour TEXT,heartbeat_count INTEGER)"
        )
        for i in (-1, 0, 1, 168, 169):
            stamp = (START - timedelta(hours=i)).isoformat()
            db.execute("INSERT INTO discord_activity VALUES ('1',?,5)", (stamp,))
            db.execute("INSERT INTO collection_coverage VALUES ('1',?,60)", (stamp,))
    original = path.read_bytes()
    start, end, [(hours, days), (other, _)] = p.report(
        path, "7d", START + timedelta(hours=17)
    )
    assert start == START - timedelta(days=7) and end == START
    assert sum(r["n"] for r in hours) == 2
    assert hours[23]["total"] == days[6]["total"] == days[0]["total"] == 5
    assert sum(r["n"] for r in other) == 0
    assert original == path.read_bytes()
    monkeypatch.setattr(p, "REPORTING_GUILDS", {3})
    with pytest.raises(ValueError):
        p.report(path, "7d", START)


def test_missing(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(ValueError):
        p.report(path, "7d", START)
    assert not path.exists()
