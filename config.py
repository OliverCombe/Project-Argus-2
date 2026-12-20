
import os
from pathlib import Path

from dotenv import dotenv_values

from security.credentials import CREDENTIAL_VARIABLES, CredentialStore

BASE_DIR = Path(__file__).resolve().parent

_SECRETS = frozenset(CREDENTIAL_VARIABLES.values()) | {"DISCORD_TOKEN", "ARGUS_API_KEY"}


def _load_settings():
    for name, value in dotenv_values(BASE_DIR / ".env", interpolate=False).items():
        if name not in _SECRETS and value is not None:
            os.environ.setdefault(name, value)


def load_credentials():
    values = dotenv_values(BASE_DIR / ".env", interpolate=False)
    values.update({name: os.environ[name] for name in _SECRETS if name in os.environ})
    return CredentialStore(values)


_load_settings()

DB_PATH = BASE_DIR / "argus.db"

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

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


def _guild_number(value):
    if type(value) is int:
        number = value
    elif (
        isinstance(value, str)
        and 1 <= len(value) <= 20
        and value.isascii()
        and value.isdecimal()
        and not value.startswith("0")
    ):
        number = int(value)
    else:
        return None
    return number if 0 < number < 2**64 else None


def is_authorized_guild(guild_id):
    number = _guild_number(guild_id)
    return number is not None and number in ALLOWED_GUILDS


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

def parse_id_set(variable):

    return frozenset(
        int(value.strip())
        for value in os.getenv(variable, "").split(",")
        if value.strip()
    )


CONTROL_GUILD_ID = int(
    os.getenv("ARGUS_CONTROL_GUILD_ID") or "0"
)

OPERATOR_IDS = parse_id_set(
    "ARGUS_OPERATOR_IDS"
)

REPORTING_GUILDS = parse_id_set(
    "ARGUS_REPORTING_GUILD_IDS"
)


if not REPORTING_GUILDS.issubset(ALLOWED_GUILDS):

    raise RuntimeError(
        "Reporting guilds must also be authorized "
        "monitoring guilds."
    )


def is_authorized_operator(guild_id, user_id):

    try:

        return (
            CONTROL_GUILD_ID != 0
            and int(guild_id) == CONTROL_GUILD_ID
            and int(user_id) in OPERATOR_IDS
        )

    except (ValueError, TypeError):

        return False


def is_reporting_guild(guild_id):
    number = _guild_number(guild_id)
    return (
        number is not None
        and number in ALLOWED_GUILDS
        and number in REPORTING_GUILDS
    )


ONTOLOGY_SYNC_INTERVAL_SECONDS = int(
    os.getenv(
        "ONTOLOGY_SYNC_INTERVAL_SECONDS",
        "300"
    )
)

if ONTOLOGY_SYNC_INTERVAL_SECONDS < 30:

    raise ValueError(
        "Ontology synchronization interval "
        "must be at least 30 seconds."
    )
