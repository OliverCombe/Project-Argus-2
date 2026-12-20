import sqlite3
from datetime import datetime, timezone

import pytest

import verify_quality as q


@pytest.fixture(autouse=True)
def thresholds(monkeypatch):
    monkeypatch.setattr(q, "RELIABLE_COVERAGE_THRESHOLD", .95)
    monkeypatch.setattr(q, "PARTIAL_COVERAGE_THRESHOLD", .5)


@pytest.mark.parametrize("beats,key", [
    (0, "unknown"), (1, "insufficient"), (29, "insufficient"), (30, "partial"),
    (56, "partial"), (57, "reliable"), (60, "reliable"), (61, "invalid"), (-1, "invalid"),
])
def test_boundary(beats, key):
    result = q.summarize([(0, beats)])
    assert result[key] == 1
    assert result["quiet"] == int(key == "reliable")


def test_average():
    result = q.summarize([(0, 60), (900, 0), (70, 33), (4, 60), (1, 1)])
    assert result["mean"] == 2
    assert result["unverified_messages"] == 971
    assert result["longest_gap"] == 2


def test_missing():
    assert q.summarize([(0, 0)])["mean"] is None


@pytest.mark.parametrize("size", [23, 24])
def test_spikes(size):
    assert q.summarize([(0, 60)] * size + [(100, 60)])["spikes"] == int(size == 24)


def test_scope_and_window(test_db, monkeypatch):
    monkeypatch.setattr(q, "REPORTING_GUILDS", {111111})
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    first = "2026-01-01T00:00:00+00:00"
    with sqlite3.connect(test_db) as db:
        db.execute("INSERT INTO collection_coverage VALUES ('111111',?,60)", (first,))
        db.executemany("INSERT INTO discord_activity VALUES (?,?,?,?)", [
            ("111111", "1", first, 3), ("111111", "2", first, 5),
            ("222222", "3", first, 80), ("111111", "1", now.isoformat(), 40),
        ])
    result, = q.report(test_db, "24h", now)
    assert result["mean"] == 8
    assert result["unknown"] == 23
    assert result["unverified_messages"] == 0
