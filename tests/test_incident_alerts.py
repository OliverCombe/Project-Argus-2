import json
import sqlite3
import sys
from contextlib import closing

import httpx
import pytest

import incident_alerts as alerts
import monitor_incidents as monitor


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        monitor.initialize(conn)
        yield conn


@pytest.fixture
def discord():
    posts = []
    codes = []

    def handler(request):
        assert request.url.path == "/api/v10/channels/22/messages"
        posts.append(json.loads(request.content))
        return httpx.Response(codes.pop(0) if codes else 200, json={"id": "5", "channel_id": "22"})

    with httpx.Client(base_url="https://discord.com/api/v10/", transport=httpx.MockTransport(handler)) as client:
        yield client, posts, codes


def observe(db, status):
    with db:
        monitor.record(db, "runtime", status, "2026-12-20T12:00:00+00:00")


def test_sequence(db, discord):
    client, posts, _ = discord
    for status in ("REVIEW", "REVIEW", "INCOMPLETE", "PASS", "PASS", "REVIEW"):
        observe(db, status)
        assert alerts.deliver(db, client, "11", "22") == 0
    assert [p["content"].split(" | ")[1] for p in posts] == ["OPENED", "RESOLVED", "OPENED"]
    assert all(p["allowed_mentions"] == {"parse": []} for p in posts)


def test_backlog(db, discord):
    client, posts, _ = discord
    observe(db, "REVIEW")
    observe(db, "PASS")
    alerts.deliver(db, client, "11", "22")
    assert not posts
    observe(db, "REVIEW")
    observe(db, "PASS")
    alerts.deliver(db, client, "11", "22")
    assert len(posts) == 2


@pytest.mark.parametrize("code", [302, 401, 403, 429, 500])
def test_retry(db, discord, code):
    client, posts, codes = discord
    observe(db, "INCOMPLETE")
    codes.append(code)
    with pytest.raises(alerts.AlertError):
        alerts.deliver(db, client, "11", "22")
    observe(db, "PASS")
    alerts.deliver(db, client, "11", "22")
    assert posts[0] == posts[1]
    assert posts[1]["enforce_nonce"]
    assert "RESOLVED" in posts[2]["content"]


def test_pinning(db, discord):
    client, posts, _ = discord
    alerts.deliver(db, client, "11", "22")
    observe(db, "REVIEW")
    with pytest.raises(alerts.AlertError):
        alerts.deliver(db, client, "11", "33")
    assert not posts


@pytest.mark.parametrize("guild,channel,kind", [("12", "22", 0), ("11", "23", 0), ("11", "22", 1)])
def test_wrong_target(guild, channel, kind):
    def handler(request):
        assert request.method == "GET"
        return httpx.Response(200, json={"guild_id": guild, "id": channel, "type": kind})

    with httpx.Client(base_url="https://discord.com/", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(alerts.AlertError):
            alerts.validate(client, "11", "22")


def test_persistence(tmp_path, discord):
    client, posts, _ = discord
    tmp_path.chmod(0o700)
    path = tmp_path / "incidents.db"
    path.touch(mode=0o600)
    with closing(sqlite3.connect(path)) as conn:
        monitor.initialize(conn)
        observe(conn, "REVIEW")
    for _ in range(2):
        assert alerts.dispatch(tmp_path, client, "11", "22") == 0
    assert len(posts) == 1


@pytest.mark.parametrize("args,guild,expected", [
    ([], "11", 0), (["--test"], "11", 1), (["--send"], "33", 0),
])
def test_cli(monkeypatch, args, guild, expected, capsys):
    calls = []
    original = httpx.Client

    def handler(request):
        calls.append(request.method)
        assert request.headers["Authorization"] == "Bot fake-token"
        if request.method == "GET":
            return httpx.Response(200, json={"guild_id": guild, "id": "22", "type": 0})
        return httpx.Response(200, json={"id": "4", "channel_id": "22"})

    def client(**kwargs):
        assert not kwargs["follow_redirects"]
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(alerts, "private_creation", lambda: None)
    monkeypatch.setattr(alerts, "destination", lambda: ("11", "22"))
    monkeypatch.setattr(sys, "argv", ["incident_alerts.py", *args])
    monkeypatch.setenv("DISCORD_TOKEN", "fake-token")
    monkeypatch.setattr(httpx, "Client", client)
    monkeypatch.setattr(alerts, "dispatch", lambda *a: pytest.fail("unexpected dispatch"))
    assert alerts.main() == (0 if guild == "11" else 2)
    assert calls == ["GET"] + ["POST"] * expected
    assert "fake-token" not in capsys.readouterr().out
