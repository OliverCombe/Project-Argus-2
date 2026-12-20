import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import verify_runtime as runtime

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("minutes,expected", [
    (-1, "future"), (0, "ok"), (2, "ok"), (3, "stale (3 min)"),
])
def test_age(minutes, expected):
    assert runtime.freshness((NOW - timedelta(minutes=minutes)).isoformat(), NOW) == expected


@pytest.mark.parametrize("value", ["bad", "2026-01-01T00:00:00", "2026-01-01T00:00:01+00:00"])
def test_invalid(value):
    assert runtime.freshness(value, NOW) == "invalid"


@pytest.mark.parametrize("code,state,expected", [
    (0, b"state = running", "ok"), (0, b"state = waiting", "stopped"),
    (1, b"", "unavailable"), (0, b"", "unknown state"),
])
def test_agent(monkeypatch, code, state, expected):
    result = SimpleNamespace(returncode=code, stdout=state)
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **kw: result)
    assert runtime.agent("test") == expected


@pytest.mark.parametrize("status,body,ok", [
    (200, {"system": "ARGUS", "status": "operational"}, True),
    (200, {"status": "operational"}, False), (503, {}, False), (200, [], False),
])
def test_endpoint(monkeypatch, status, body, ok):
    monkeypatch.setattr(runtime, "API_URL", "http://127.0.0.1:8000")
    response = SimpleNamespace(status_code=status, json=lambda: body)
    monkeypatch.setattr(runtime.httpx, "get", lambda *a, **kw: response)
    assert (runtime.endpoint() == "ok") is ok


def test_isolation(tmp_path, monkeypatch, capsys):
    path = tmp_path / "sample.db"
    monkeypatch.setattr(runtime, "DB_PATH", path)
    monkeypatch.setattr(runtime, "ALLOWED_GUILDS", {1, 2})
    monkeypatch.setattr(runtime, "agent", lambda label: "ok")
    monkeypatch.setattr(runtime, "endpoint", lambda: "ok")
    assert runtime.check() == 1
    assert not path.exists()
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("CREATE TABLE collection_heartbeats(guild_id TEXT, minute TEXT)")
        stamp = datetime.now(timezone.utc).replace(second=0, microsecond=0).isoformat()
        db.execute("INSERT INTO collection_heartbeats VALUES ('1', ?)", (stamp,))
        assert runtime.check() == 1
        assert "Heartbeat 2 | missing" in capsys.readouterr().out
        db.execute("INSERT INTO collection_heartbeats VALUES ('2', ?)", (stamp,))
        assert runtime.check() == 0
