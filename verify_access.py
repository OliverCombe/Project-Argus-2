"""Read-only smoke checks for the local ARGUS deployment."""
from urllib.parse import urlsplit

import httpx

import config
from security.client_keys import API_BASE, STORE
from security.models import CredentialRole


def main():
    if urlsplit(API_BASE).hostname not in {"127.0.0.1", "::1"}:
        raise SystemExit("Set ARGUS_API_URL to the numeric loopback address first.")
    local = CredentialRole.LOCAL_ANALYTICS
    reporting = CredentialRole.REPORTING
    checks = [
        ("/", None, 200),
        ("/statistics", None, 401),
        ("/statistics", reporting, 200),
        ("/statistics", CredentialRole.INGESTION, 403),
        ("/system/ontology", CredentialRole.ADMINISTRATION, 200),
        ("/system/ontology", reporting, 403),
        ("/ontology/objects?limit=1", reporting, 200),
        ("/ontology/objects?limit=1", local, 403),
    ]
    hidden = config.ALLOWED_GUILDS - config.REPORTING_GUILDS
    for group, expected in [(config.REPORTING_GUILDS, 200), (hidden, 403)]:
        if not group:
            print("SKIP: no configured guild for reporting HTTP", expected)
            continue
        for metric in ("activity", "trends", "coverage"):
            path = f"/discord/{metric}/{min(group)}?period=24h"
            checks.extend([
                (path, local, 200), (path, reporting, 403),
                ("/reporting" + path, local, 403),
                ("/reporting" + path, reporting, expected),
            ])
    failures = 0
    with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
        for index, (path, role, expected) in enumerate(checks, 1):
            headers = {"X-API-Key": STORE.get_key(role)} if role else {}
            try:
                actual = client.get(API_BASE + path, headers=headers).status_code
            except httpx.HTTPError as exc:
                actual = type(exc).__name__
            failures += actual != expected
            print(index, "PASS" if actual == expected else "FAIL",
                  role.value if role else "anonymous", path.split("?")[0],
                  "expected", expected, "got", actual)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
