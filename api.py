import asyncio
import hashlib
import json
import logging
import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, Field, field_validator

from config import (
    DB_PATH,
    MAINTENANCE_INTERVAL_HOURS,
    MAX_BATCH_AGE_DAYS,
    PARTIAL_COVERAGE_THRESHOLD,
    RELIABLE_COVERAGE_THRESHOLD,
    is_authorized_guild,
    is_reporting_guild,
)
from maintenance import run_maintenance
from ontology.query import OntologyQueryEngine
from ontology.resolver import ObservationResolver
from ontology.routes import router as ontology_router
from ontology.service import OntologyService
from security.body_limits import TelemetryBodyLimit
from security.models import Permission
from security.runtime import guard

logger = logging.getLogger("uvicorn.error")


async def maintenance_loop():

    while True:

        try:

            await asyncio.to_thread(
                run_maintenance
            )

            logger.info(
                "ARGUS maintenance completed."
            )

        except Exception:  # noqa: BLE001 - Keep periodic maintenance running after job failures.

            logger.error(
                "ARGUS maintenance failed"
            )

        await asyncio.sleep(
            MAINTENANCE_INTERVAL_HOURS * 3600
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    from security.storage import private_creation

    private_creation()

    ontology_service = OntologyService(
        db_path=DB_PATH
    )

    app.state.ontology_service = ontology_service

    app.state.ontology_query_engine = OntologyQueryEngine(
    db_path=DB_PATH
    )
    
    app.state.ontology_observation_resolver = ObservationResolver(
    db_path=DB_PATH
    )

    maintenance_task = asyncio.create_task(
        maintenance_loop()
    )

    ontology_task = asyncio.create_task(
        ontology_service.run()
    )

    try:

        yield

    finally:

        maintenance_task.cancel()
        ontology_task.cancel()

        await asyncio.gather(
            maintenance_task,
            ontology_task,
            return_exceptions=True
        )

app = FastAPI(
    title="ARGUS Intelligence API",
    description="Gameplay telemetry and aggregate analytics",
    version="0.1.0",
    lifespan=lifespan
)

app.add_middleware(TelemetryBodyLimit)
app.include_router(ontology_router)

@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _error: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request parameters."},
    )


def authorize_guild(guild_id: str):

    if not is_authorized_guild(guild_id):

        raise HTTPException(
            status_code=403,
            detail="Unauthorized Discord server"
        )


class Event(BaseModel, extra="forbid"):
    source: Literal["roblox", "simulation"]
    event_type: Literal[
        "server_population",
        "session_duration",
        "resource_transaction"
    ]
    value: float = Field(strict=True, ge=0, le=1e12, allow_inf_nan=False)


@app.get("/")
def root():
    return {
        "system": "ARGUS",
        "status": "operational",
        "version": "0.1.0"
    }


@app.post("/events", dependencies=[guard(Permission.SUBMIT_EVENTS)])
def create_event(event: Event):

    timestamp = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(DB_PATH) as db:
        cursor = db.execute("""
            INSERT INTO events
            (source, event_type, timestamp, value)
            VALUES (?, ?, ?, ?)
        """, (
            event.source,
            event.event_type,
            timestamp,
            event.value
        ))

        event_id = cursor.lastrowid

    return {
        "status": "recorded",
        "event_id": event_id
    }


@app.get("/statistics", dependencies=[guard(Permission.READ_STATISTICS)])
def statistics():

    with sqlite3.connect(DB_PATH) as db:

        total = db.execute("""
            SELECT COUNT(*) FROM events
        """).fetchone()[0]

        breakdown = db.execute("""
            SELECT event_type, COUNT(*)
            FROM events
            GROUP BY event_type
        """).fetchall()

    return {
        "total_events": total,
        "breakdown": dict(breakdown)
    }





@app.get(
    "/discord/activity/{guild_id}",
    dependencies=[guard(Permission.READ_LOCAL_ACTIVITY)]
)
def get_discord_activity(
    guild_id: str,
    period: Literal["1h", "24h", "7d", "30d", "all"] = "all"
):
    authorize_guild(guild_id)

    periods = {
        "1h": 1,
        "24h": 24,
        "7d": 168,
        "30d": 720
    }

    conditions = ["guild_id = ?"]
    parameters = [guild_id]

    if period != "all":
        current_hour = datetime.now(timezone.utc).replace(
            minute=0, second=0, microsecond=0
        )

        cutoff = current_hour - timedelta(
            hours=periods[period] - 1
        )

        conditions.append("hour >= ?")
        parameters.append(cutoff.isoformat())

    where_clause = " AND ".join(conditions)

    with sqlite3.connect(DB_PATH) as db:

        total = db.execute(f"""
            SELECT COALESCE(SUM(message_count), 0)
            FROM discord_activity
            WHERE {where_clause}
        """, parameters).fetchone()[0]

        channels = db.execute(f"""
            SELECT channel_id, SUM(message_count)
            FROM discord_activity
            WHERE {where_clause}
            GROUP BY channel_id
            ORDER BY SUM(message_count) DESC
        """, parameters).fetchall()

    return {
        "period": period,
        "total_messages": total,
        "channels": [
            {
                "channel_id": channel_id,
                "messages": count
            }
            for channel_id, count in channels
        ]
    }


@app.get(
    "/discord/trends/{guild_id}",
    dependencies=[guard(Permission.READ_LOCAL_TRENDS)]
)
def get_discord_trends(
    guild_id: str,
    period: Literal["24h", "7d", "30d"] = "7d"
):

    authorize_guild(guild_id)

    periods = {
        "24h": 24,
        "7d": 168,
        "30d": 720
    }

    hours = periods[period]

    current_hour = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0
    )

    cutoff = current_hour - timedelta(hours=hours)

    with sqlite3.connect(DB_PATH) as db:

        activity_records = db.execute("""
            SELECT hour, SUM(message_count)
            FROM discord_activity
            WHERE guild_id = ?
            AND hour >= ?
            AND hour < ?
            GROUP BY hour
        """, (
            guild_id,
            cutoff.isoformat(),
            current_hour.isoformat()
        )).fetchall()

        coverage_records = db.execute("""
            SELECT hour, heartbeat_count
            FROM collection_coverage
            WHERE guild_id = ?
            AND hour >= ?
            AND hour < ?
        """, (
            guild_id,
            cutoff.isoformat(),
            current_hour.isoformat()
        )).fetchall()

    activity = dict(activity_records)
    coverage = dict(coverage_records)

    timeline = []

    for i in range(hours):

        timestamp = (
            cutoff + timedelta(hours=i)
        ).isoformat()

        messages = activity.get(timestamp, 0)
        heartbeats = coverage.get(timestamp, 0)

        coverage_ratio = min(heartbeats / 60, 1.0)

        if heartbeats == 0:
            quality = "unknown"

        elif coverage_ratio >= RELIABLE_COVERAGE_THRESHOLD:
            quality = "reliable"

        elif coverage_ratio >= PARTIAL_COVERAGE_THRESHOLD:
            quality = "partial"

        else:
            quality = "insufficient"

        timeline.append({
            "timestamp": timestamp,
            "messages": messages,
            "heartbeats": heartbeats,
            "coverage": coverage_ratio,
            "quality": quality
        })

    return {
        "period": period,
        "timeline": timeline
    }


def parse_activity_time(value):
    # Reject epoch coercion and precision loss before checking bucket alignment.
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", value
    ):
        raise ValueError("Expected an ISO timestamp with a UTC offset.")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError("Timestamp outside UTC range.") from exc


ActivityTime = Annotated[datetime, BeforeValidator(parse_activity_time)]


class ActivityBatchItem(BaseModel, extra="forbid"):
    guild_id: str
    channel_id: str
    hour: ActivityTime
    message_count: int = Field(strict=True, ge=1, le=1000000)

    @field_validator("hour")
    @classmethod
    def validate_hour(cls, value):
        if value.minute or value.second or value.microsecond:
            raise ValueError("Expected the start of a UTC hour.")
        return value

    @field_validator("channel_id")
    @classmethod
    def validate_channel(cls, value):
        if not (
            1 <= len(value) <= 20 and value.isascii() and value.isdecimal()
            and not value.startswith("0") and int(value) < 2**64
        ):
            raise ValueError("Invalid channel identifier.")
        return value


class ActivityBatch(BaseModel, extra="forbid"):

    batch_id: UUID

    created_at: ActivityTime

    events: list[ActivityBatchItem] = Field(
        min_length=1,
        max_length=5000
    )

    @field_validator("events")
    @classmethod
    def unique_buckets(cls, events):
        buckets = {(e.guild_id, e.channel_id, e.hour) for e in events}
        if len(buckets) != len(events):
            raise ValueError("Duplicate activity bucket.")
        return events


@app.post(
    "/discord/activity/batch",
    dependencies=[guard(Permission.SUBMIT_ACTIVITY)]
)
def record_activity_batch(batch: ActivityBatch):

    now = datetime.now(timezone.utc)

    created_at = batch.created_at

    cutoff = now - timedelta(
        days=MAX_BATCH_AGE_DAYS
    )

    if created_at < cutoff:

        raise HTTPException(
            status_code=410,
            detail="Batch has expired."
        )

    if created_at > now + timedelta(minutes=5):

        raise HTTPException(
            status_code=422,
            detail="Batch timestamp is in the future."
        )

    oldest_hour = cutoff.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    current_hour = now.replace(
        minute=0,
        second=0,
        microsecond=0
    )

    records = []
    eligible = []
    expired_messages = 0

    for event in batch.events:

        authorize_guild(event.guild_id)

        hour = event.hour

        if hour > current_hour:

            raise HTTPException(
                status_code=422,
                detail="Event timestamp is in the future."
            )

        if hour > created_at:
            raise HTTPException(
                status_code=422,
                detail="Event hour follows batch creation."
            )

        records.append((
            event.guild_id,
            event.channel_id,
            hour.isoformat(),
            event.message_count
        ))

        if hour < oldest_hour:
            expired_messages += event.message_count
        else:
            eligible.append(records[-1])

    # Keep the original receipt identity even as the retention cutoff moves.
    if not eligible:
        raise HTTPException(status_code=410, detail="Event has expired.")

    canonical = json.dumps(
        [created_at.isoformat(), sorted(records)], separators=(",", ":")
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    batch_id = str(batch.batch_id)
    expired = len(records) - len(eligible)
    skipped = {}
    if expired:
        skipped = {
            "expired_records": expired,
            "expired_messages": expired_messages,
        }
    records = eligible

    with sqlite3.connect(DB_PATH, timeout=30) as db:
        # Serialize the legacy schema upgrade and ID claim with the activity writes.
        db.execute("BEGIN IMMEDIATE")
        columns = db.execute("PRAGMA table_info(processed_batches)")
        if "payload_sha256" not in {row[1] for row in columns}:
            db.execute("ALTER TABLE processed_batches ADD COLUMN payload_sha256 TEXT")

        result = db.execute("""
            INSERT INTO processed_batches (batch_id, payload_sha256)
            VALUES (?, ?) ON CONFLICT(batch_id) DO NOTHING
        """, (batch_id, digest))

        if result.rowcount == 0:
            previous = db.execute(
                "SELECT payload_sha256 FROM processed_batches WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()[0]
            # Original payloads cannot be reconstructed from legacy aggregates.
            if previous is not None and previous != digest:
                raise HTTPException(status_code=409, detail="Batch ID conflict.")
            return {"status": "already_processed"}

        db.executemany("""
            INSERT INTO discord_activity (
                guild_id,
                channel_id,
                hour,
                message_count
            )

            VALUES (?, ?, ?, ?)

            ON CONFLICT (
                guild_id,
                channel_id,
                hour
            )

            DO UPDATE SET message_count =
                message_count + excluded.message_count
        """, records)

    return {
        "status": "recorded",
        **skipped,
        "records": len(records),
        "messages": sum(
            record[3] for record in records
        )
    }

@app.get(
    "/system/database",
    dependencies=[guard(Permission.READ_DATABASE_HEALTH)]
)
def database_health():

    with sqlite3.connect(DB_PATH) as db:

        tables = [
            "events",
            "discord_activity",
            "processed_batches",
            "collection_coverage",
            "collection_heartbeats",
            "maintenance_log",
            "ontology_objects",
            "ontology_relationships",
        ]

        counts = {}

        for table in tables:

            counts[table] = db.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        integrity = db.execute(
            "PRAGMA quick_check"
        ).fetchone()[0]

        last_maintenance = db.execute("""
            SELECT timestamp
            FROM maintenance_log
            ORDER BY maintenance_id DESC
            LIMIT 1
        """).fetchone()

    return {
        "integrity": integrity,
        "database_size_bytes": DB_PATH.stat().st_size,
        "tables": counts,
        "last_maintenance": (
            last_maintenance[0]
            if last_maintenance else None
        )
    }

class Heartbeat(BaseModel, extra="forbid"):
    guild_id: str


@app.post(
    "/discord/heartbeat",
    dependencies=[guard(Permission.SUBMIT_HEARTBEAT)]
)
def record_heartbeat(heartbeat: Heartbeat):

    authorize_guild(heartbeat.guild_id)

    now = datetime.now(timezone.utc)

    minute = now.replace(
        second=0,
        microsecond=0
    ).isoformat()

    hour = now.replace(
        minute=0,
        second=0,
        microsecond=0
    ).isoformat()

    with sqlite3.connect(DB_PATH, timeout=30) as db:

        result = db.execute("""
            INSERT OR IGNORE INTO collection_heartbeats
            (guild_id, minute)
            VALUES (?, ?)
        """, (
            heartbeat.guild_id,
            minute
        ))

        if result.rowcount == 0:
            return {"status": "already_recorded"}

        db.execute("""
            INSERT INTO collection_coverage
            (guild_id, hour, heartbeat_count)
            VALUES (?, ?, 1)

            ON CONFLICT(guild_id, hour)
            DO UPDATE SET heartbeat_count =
                heartbeat_count + 1
        """, (
            heartbeat.guild_id,
            hour
        ))

    return {"status": "recorded"}

@app.get(
    "/discord/coverage/{guild_id}",
    dependencies=[guard(Permission.READ_LOCAL_COVERAGE)]
)
def get_collection_coverage(
    guild_id: str,
    period: Literal["24h", "7d", "30d"] = "24h"
):

    authorize_guild(guild_id)

    periods = {
        "24h": 24,
        "7d": 168,
        "30d": 720
    }

    hours = periods[period]

    current_hour = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0
    )

    # Exclude the incomplete current hour.
    cutoff = current_hour - timedelta(hours=hours)

    with sqlite3.connect(DB_PATH) as db:

        records = db.execute("""
            SELECT hour, heartbeat_count
            FROM collection_coverage
            WHERE guild_id = ?
            AND hour >= ?
            AND hour < ?
            ORDER BY hour ASC
        """, (
            guild_id,
            cutoff.isoformat(),
            current_hour.isoformat()
        )).fetchall()

    recorded = dict(records)

    timeline = []

    for i in range(hours):

        timestamp = (
            cutoff + timedelta(hours=i)
        ).isoformat()

        count = recorded.get(timestamp, 0)

        timeline.append({
            "timestamp": timestamp,
            "heartbeats": count,
            "coverage": min(count / 60, 1.0)
        })

    total_heartbeats = sum(
        item["heartbeats"] for item in timeline
    )

    expected_heartbeats = hours * 60

    return {
        "period": period,
        "total_heartbeats": total_heartbeats,
        "expected_heartbeats": expected_heartbeats,
        "coverage_percentage": round(
            total_heartbeats / expected_heartbeats * 100,
            2
        ),
        "timeline": timeline
    }

@app.get(
    "/system/ontology",
    dependencies=[guard(Permission.READ_ONTOLOGY_HEALTH)]
)
def ontology_health(request: Request):

    service = getattr(
        request.app.state,
        "ontology_service",
        None
    )

    if service is None:

        raise HTTPException(
            status_code=503,
            detail="Ontology service is unavailable."
        )

    status = service.get_status()

    if status["last_error"] is not None:

        health = "degraded"

    elif status["last_success"] is None:

        health = "initializing"

    else:

        health = "operational"

    return {
        "status": health,
        **status
    }


@app.get(
    "/reporting/discord/activity/{guild_id}",
    dependencies=[guard(Permission.READ_REPORTING_ACTIVITY)],
)
def reporting_activity(
    guild_id: str,
    period: Literal["1h", "24h", "7d", "30d", "all"] = "all"
):
    if not is_reporting_guild(guild_id):
        raise HTTPException(status_code=403, detail="Reporting access denied.")
    return get_discord_activity(guild_id, period)


@app.get(
    "/reporting/discord/trends/{guild_id}",
    dependencies=[guard(Permission.READ_REPORTING_TRENDS)],
)
def reporting_trends(
    guild_id: str,
    period: Literal["24h", "7d", "30d"] = "7d"
):
    if not is_reporting_guild(guild_id):
        raise HTTPException(status_code=403, detail="Reporting access denied.")
    return get_discord_trends(guild_id, period)


@app.get(
    "/reporting/discord/coverage/{guild_id}",
    dependencies=[guard(Permission.READ_REPORTING_COVERAGE)],
)
def reporting_coverage(
    guild_id: str,
    period: Literal["24h", "7d", "30d"] = "24h"
):
    if not is_reporting_guild(guild_id):
        raise HTTPException(status_code=403, detail="Reporting access denied.")
    return get_collection_coverage(guild_id, period)
