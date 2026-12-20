import sqlite3

import pytest

import config
from tests.test_api import make_batch


@pytest.mark.parametrize("alias", [
    "0111111", "+111111", "111_111", " 111111", "111111 ",
    "１１１１１１", 111111.9, 111111.0, b"111111", True,
])
def test_reject_guild_alias(alias):
    assert not config.is_authorized_guild(alias)
    assert not config.is_reporting_guild(alias)


@pytest.mark.parametrize("metric", ["activity", "coverage", "trends"])
def test_reporting_requires_both_lists(api_client, auth_headers, monkeypatch, metric):
    monkeypatch.setattr(config, "ALLOWED_GUILDS", frozenset({222222}))
    assert not config.is_reporting_guild("111111")
    response = api_client.get(
        f"/reporting/discord/{metric}/111111", headers=auth_headers
    )
    assert response.status_code == 403


@pytest.mark.parametrize("denied", ["0111111", "999999"])
def test_batch_scope_is_atomic(api_client, ingestion_headers, test_db, denied):
    payload = make_batch()
    payload["events"].extend(make_batch(denied)["events"])
    response = api_client.post(
        "/discord/activity/batch", json=payload, headers=ingestion_headers
    )
    assert response.status_code == 403
    with sqlite3.connect(test_db) as db:
        assert db.execute("SELECT COUNT(*) FROM discord_activity").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM processed_batches").fetchone() == (0,)


def test_heartbeat_alias_denied(api_client, ingestion_headers):
    response = api_client.post(
        "/discord/heartbeat", json={"guild_id": "0111111"}, headers=ingestion_headers
    )
    assert response.status_code == 403
