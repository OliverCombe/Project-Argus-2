import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

import compare_activity as c

NOW = datetime(2026, 1, 1, 12, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize("size,minimum", [(24, 20), (168, 135)])
def test_threshold(size, minimum):
    before = [1] * size
    after = [2] * minimum + [None] * (size - minimum)
    assert c.compare(before, after)["percent"] == 100
    after[0] = None
    result = c.compare(before, after)
    assert not result["ready"]
    assert result["percent"] is None


def test_quiet():
    assert c.compare([0], [3])["percent"] is None
    assert c.compare([3], [0])["percent"] == -100


def test_pairs():
    result = c.compare([1, 100, None, 3, 4], [2, None, 100, 4, 8])
    assert (result["previous"], result["recent"]) == (8, 14)
    assert result["mean_delta"] == 2
    assert result["median_delta"] == 1


def test_no_overlap():
    assert c.compare([1, None], [None, 1])["matched"] == 0


@pytest.mark.parametrize("bad", [-1, True, 1.5, "4"])
def test_invalid(bad):
    with pytest.raises(ValueError):
        c.compare([bad], [None])


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "REPORTING_GUILDS", {2, 1})
    monkeypatch.setattr(c, "is_reporting_guild", lambda g: g in (1, 2))
    monkeypatch.setattr(c, "RELIABLE_COVERAGE_THRESHOLD", 0.95)
    path = tmp_path / "sample.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute(
            "CREATE TABLE discord_activity(guild_id TEXT, hour TEXT, message_count INTEGER)"
        )
        db.execute(
            "CREATE TABLE collection_coverage(guild_id TEXT, hour TEXT, heartbeat_count INTEGER)"
        )
        for t in (0, 1, 25, 24, 48, 49):
            stamp = (NOW.replace(minute=0) - timedelta(hours=t)).isoformat()
            db.execute("INSERT INTO collection_coverage VALUES ('1', ?, 57)", (stamp,))
            for amount in (t, 1):
                db.execute(
                    "INSERT INTO discord_activity VALUES ('1', ?, ?)", (stamp, amount)
                )
        yield path, db


def test_window_and_scope(sample):
    path, _ = sample
    original = path.read_bytes()
    end, (one, two) = c.report(path, "24h", NOW)
    assert end == NOW.replace(minute=0)
    assert (one["matched"], one["previous"], one["recent"]) == (2, 75, 27)
    assert two["matched"] == 0
    assert path.read_bytes() == original


def test_partial(sample):
    path, db = sample
    db.execute("UPDATE collection_coverage SET heartbeat_count=56")
    assert c.report(path, "24h", NOW)[1][0]["matched"] == 0


def test_invalid_coverage(sample):
    path, db = sample
    db.execute("UPDATE collection_coverage SET heartbeat_count=61")
    with pytest.raises(ValueError):
        c.report(path, "24h", NOW)


def test_reliable_silence(sample):
    path, db = sample
    db.execute("DELETE FROM discord_activity")
    result = c.report(path, "24h", NOW)[1][0]
    assert result["matched"] == 2 and result["recent"] == 0


def test_scope(sample, monkeypatch):
    monkeypatch.setattr(c, "REPORTING_GUILDS", {1, 3})
    with pytest.raises(ValueError):
        c.report(sample[0], "24h", NOW)


def test_missing(tmp_path):
    path = tmp_path / "none.db"
    with pytest.raises(ValueError):
        c.report(path, "24h", NOW)
    assert not path.exists()
