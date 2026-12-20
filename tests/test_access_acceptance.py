import pytest

import api

ROUTES = {
    ("POST", "/events"): "a",
    ("POST", "/discord/activity/batch"): "a",
    ("POST", "/discord/heartbeat"): "a",
    ("GET", "/statistics"): "c",
    ("GET", "/system/database"): "d",
    ("GET", "/system/ontology"): "d",
    ("GET", "/ontology/search"): "c",
    ("GET", "/ontology/objects"): "c",
}
for metric in ("activity", "trends", "coverage"):
    path = f"/discord/{metric}/{{guild_id}}"
    ROUTES["GET", path] = "b"
    ROUTES["GET", "/reporting" + path] = "c"

for suffix in (
    "", "/parent", "/children", "/relationships", "/descendants",
    "/observations", "/observation-types",
):
    ROUTES["GET", "/ontology/objects/{object_id}" + suffix] = "c"


def test_documented_access_inventory():
    methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    actual = {
        (method.upper(), path)
        for path, operations in api.app.openapi()["paths"].items()
        for method in operations if method in methods
    }
    assert actual == set(ROUTES) | {("GET", "/")}


@pytest.mark.parametrize("method,path,credential,expected", [
    (method, path, credential, 401 if credential in (None, "e") else 403)
    for (method, path), allowed in ROUTES.items()
    for credential in (None, "a", "b", "c", "d", "e")
    if credential != allowed
])
def test_real_route_denial(api_client, method, path, credential, expected):
    url = path.format(guild_id="111111", object_id="missing")
    headers = {"X-API-Key": credential * 64} if credential else {}
    options = {"json": {}} if method == "POST" else {}
    result = api_client.request(method, url, headers=headers, **options)
    assert result.status_code == expected
    if credential:
        assert credential * 64 not in result.text
