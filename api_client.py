import httpx

from security.client_keys import API_BASE, STORE
from security.models import CredentialRole


def _role(method, path):
    if method == "POST" and path in (
        "/events", "/discord/activity/batch", "/discord/heartbeat"
    ):
        return CredentialRole.INGESTION
    if method == "GET":
        if path == "/":
            return None
        if path in ("/system/database", "/system/ontology"):
            return CredentialRole.ADMINISTRATION
        if path == "/statistics" or path.startswith(("/ontology/", "/reporting/discord/")):
            return CredentialRole.REPORTING
        if path.startswith("/discord/"):
            return CredentialRole.LOCAL_ANALYTICS
    raise ValueError("Unsupported API endpoint.")


async def _request(method, endpoint, **kwargs):
    role = _role(method, endpoint.partition("?")[0])
    headers = {"x-api-key": STORE.get_key(role)} if role else {}
    async with httpx.AsyncClient(
        timeout=10, trust_env=False, follow_redirects=False
    ) as client:
        response = await client.request(
            method, API_BASE + endpoint, headers=headers, **kwargs
        )
        response.raise_for_status()
        return response.json()


async def get(endpoint):
    return await _request("GET", endpoint)


async def post(endpoint, data):
    return await _request("POST", endpoint, json=data)
