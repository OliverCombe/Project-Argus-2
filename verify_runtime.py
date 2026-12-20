"""One-shot ARGUS runtime check. Never restart services or write telemetry."""
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone

import httpx

from config import ALLOWED_GUILDS, API_URL, DB_PATH
from security.transport import TransportConfigurationError, validate_api_url
from services import DOMAIN, SERVICES


def agent(label):
    try:
        proc = subprocess.run(
            ["launchctl", "print", f"{DOMAIN}/{label}"],
            capture_output=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "probe failed"
    if proc.returncode:
        return "unavailable"
    for line in proc.stdout.splitlines():
        if line.strip().startswith(b"state = "):
            return "ok" if line.strip() == b"state = running" else "stopped"
    return "unknown state"


def endpoint():
    try:
        validate_api_url(API_URL)
        response = httpx.get(
            API_URL.rstrip("/") + "/", timeout=4, trust_env=False, follow_redirects=False
        )
        if response.status_code != 200:
            return f"HTTP {response.status_code}"
        data = response.json()
    except (httpx.HTTPError, ValueError, TransportConfigurationError):
        return "probe failed"
    if isinstance(data, dict) and data.get("system") == "ARGUS":
        if data.get("status") == "operational":
            return "ok"
    return "unexpected response"


def freshness(value, now):
    if value is None:
        return "missing"
    try:
        minute = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return "invalid"
    if minute.tzinfo is None or minute.second or minute.microsecond:
        return "invalid"
    age = (now - minute).total_seconds()
    if age < 0:
        return "future"
    return "ok" if age < 180 else f"stale ({int(age // 60)} min)"


def check():
    results = [(name, agent(label)) for name, label in SERVICES.items()]
    results.append(("API response", endpoint()))
    try:
        with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
            for i, guild in enumerate(sorted(ALLOWED_GUILDS), 1):
                value = db.execute(
                    "SELECT MAX(minute) FROM collection_heartbeats WHERE guild_id = ?",
                    (str(guild),),
                ).fetchone()[0]
                results.append((f"Heartbeat {i}", freshness(value, datetime.now(timezone.utc))))
    except (sqlite3.Error, OSError):
        results.append(("Heartbeat database", "probe failed"))
    for name, status in results:
        print("PASS" if status == "ok" else "REVIEW", "|", name, "|", status)
    return int(any(status != "ok" for _, status in results))


if __name__ == "__main__":
    raise SystemExit(check())
