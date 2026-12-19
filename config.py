
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

DB_PATH = BASE_DIR / "argus.db"

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

API_KEY = os.getenv("ARGUS_API_KEY")

QUEUE_DB_PATH = BASE_DIR / "argus_queue.db"

API_URL = os.getenv(
    "ARGUS_API_URL",
    "http://127.0.0.1:8000"
)

ALLOWED_GUILDS = frozenset(
    int(guild_id.strip())
    for guild_id in os.getenv(
        "DISCORD_GUILD_IDS", ""
    ).split(",")
    if guild_id.strip()
)

if not ALLOWED_GUILDS:
    raise RuntimeError(
        "No authorized Discord servers configured."
    )


def is_authorized_guild(guild_id):

    try:
        return int(guild_id) in ALLOWED_GUILDS

    except (ValueError, TypeError):
        return False

ACTIVITY_RETENTION_DAYS = int(
    os.getenv("ACTIVITY_RETENTION_DAYS", "90")
)

BATCH_RETENTION_DAYS = int(
    os.getenv("BATCH_RETENTION_DAYS", "30")
)

MAINTENANCE_INTERVAL_HOURS = int(
    os.getenv("MAINTENANCE_INTERVAL_HOURS", "6")
)

if min(
    ACTIVITY_RETENTION_DAYS,
    BATCH_RETENTION_DAYS,
    MAINTENANCE_INTERVAL_HOURS
) <= 0:
    raise RuntimeError(
        "Retention and maintenance settings must be positive."
    )

RELIABLE_COVERAGE_THRESHOLD = float(
    os.getenv("RELIABLE_COVERAGE_THRESHOLD", "0.95")
)

PARTIAL_COVERAGE_THRESHOLD = float(
    os.getenv("PARTIAL_COVERAGE_THRESHOLD", "0.50")
)

if not (
    0 < PARTIAL_COVERAGE_THRESHOLD
    < RELIABLE_COVERAGE_THRESHOLD <= 1
):
    raise RuntimeError(
        "Invalid coverage thresholds."
    )

MAX_BATCH_AGE_DAYS = int(
    os.getenv("MAX_BATCH_AGE_DAYS", "7")
)

if not (
    0 < MAX_BATCH_AGE_DAYS
    < BATCH_RETENTION_DAYS
    <= ACTIVITY_RETENTION_DAYS
):
    raise RuntimeError(
        "Invalid batch retention configuration."
    )
