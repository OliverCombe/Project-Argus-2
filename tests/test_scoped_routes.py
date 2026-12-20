import httpx
import pytest

import api_client as transport
import config


@pytest.mark.parametrize("metric", ["activity", "trends", "coverage"])
def test_scope(api_client, monkeypatch, metric, local_headers, auth_headers):
    monkeypatch.setattr(config, "REPORTING_GUILDS", frozenset({111111}))
    local = f"/discord/{metric}/222222"
    central = "/reporting" + local
    assert api_client.get(local, headers=local_headers).status_code == 200
    assert api_client.get(local, headers=auth_headers).status_code == 403
    assert api_client.get(central, headers=auth_headers).status_code == 403
    visible = central.replace("222222", "111111")
    assert api_client.get(visible, headers=local_headers).status_code == 403
    assert api_client.get(visible, headers=auth_headers).status_code == 200


@pytest.mark.parametrize("method,path,letter", [
    ("GET", "/", None),
    ("GET", "/system/database", "d"),
    ("GET", "/system/ontology", "d"),
    ("GET", "/statistics", "c"),
    ("GET", "/ontology/objects", "c"),
    ("GET", "/reporting/discord/activity/111111?period=24h", "c"),
    ("GET", "/discord/activity/111111", "b"),
    ("POST", "/discord/activity/batch", "a"),
    ("POST", "/discord/heartbeat", "a"),
    ("POST", "/events", "a"),
])
async def test_client_key(monkeypatch, method, path, letter):
    async def request(self, verb, url, **kwargs):
        assert verb == method
        assert url == "http://127.0.0.1:8000" + path
        expected = {"x-api-key": letter * 64} if letter else {}
        assert kwargs["headers"] == expected
        assert not self.follow_redirects
        return httpx.Response(200, json={}, request=httpx.Request(verb, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    if method == "GET":
        await transport.get(path)
    else:
        await transport.post(path, {})


@pytest.mark.parametrize("path", [
    "/statistics", "/system/database", "/system/ontology",
    "/ontology/objects", "/ontology/objects/example/observations",
    "/discord/activity/111111", "/reporting/discord/activity/111111",
])
def test_denied(api_client, ingestion_headers, path):
    assert api_client.get(path, headers=ingestion_headers).status_code == 403
    legacy = {"x-api-key": "argus-test-key"}
    assert api_client.get(path, headers=legacy).status_code == 401
