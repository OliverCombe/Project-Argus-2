
import os
import sqlite3
import secrets
from uuid import UUID

from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel, Field
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = BASE_DIR / "argus.db"
API_KEY = os.getenv("ARGUS_API_KEY")

if not API_KEY:
    raise RuntimeError("ARGUS_API_KEY is missing")

app = FastAPI(
    title="ARGUS Intelligence API",
    description="Gameplay telemetry and aggregate analytics",
    version="0.1.0"
)


def authenticate(
    x_api_key: str = Header(default="")
):
    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )


class Event(BaseModel):
    source: Literal["roblox", "simulation"]
    event_type: Literal[
        "server_population",
        "session_duration",
        "resource_transaction"
    ]
    value: float = Field(ge=0, le=1e12, allow_inf_nan=False)


@app.get("/")
def root():
    return {
        "system": "ARGUS",
        "status": "operational",
        "version": "0.1.0"
    }


@app.post("/events", dependencies=[Depends(authenticate)])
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


@app.get("/statistics", dependencies=[Depends(authenticate)])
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


class DiscordActivity(BaseModel):
    guild_id: str
    channel_id: str
    message_count: int = Field(default=1, ge=1, le=100000)


@app.post(
    "/discord/activity",
    dependencies=[Depends(authenticate)]
)
def record_discord_activity(event: DiscordActivity):

    hour = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0
    ).isoformat()

    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            INSERT INTO discord_activity
            (guild_id, channel_id, hour, message_count)
            VALUES (?, ?, ?, ?)

            ON CONFLICT(guild_id, channel_id, hour)
            DO UPDATE SET message_count =
                message_count + excluded.message_count
        """, (
            event.guild_id,
            event.channel_id,
            hour,
            event.message_count
        ))

    return {"status": "recorded"}



@app.get(
    "/discord/activity/{guild_id}",
    dependencies=[Depends(authenticate)]
)
def get_discord_activity(
    guild_id: str,
    period: Literal["1h", "24h", "7d", "30d", "all"] = "all"
):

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
    dependencies=[Depends(authenticate)]
)
def get_discord_trends(
    guild_id: str,
    period: Literal["24h", "7d", "30d"] = "7d"
):

    periods = {
        "24h": 24,
        "7d": 168,
        "30d": 720
    }

    hours = periods[period]

    current_hour = datetime.now(timezone.utc).replace(
        minute=0, second=0, microsecond=0
    )

    cutoff = current_hour - timedelta(hours=hours - 1)

    with sqlite3.connect(DB_PATH) as db:

        records = db.execute("""
            SELECT hour, SUM(message_count)
            FROM discord_activity
            WHERE guild_id = ?
            AND hour >= ?
            AND hour <= ?
            GROUP BY hour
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

        timeline.append({
            "timestamp": timestamp,
            "messages": recorded.get(timestamp, 0)
        })

    return {
        "period": period,
        "timeline": timeline
    }


class ActivityBatchItem(BaseModel):
    guild_id: str
    channel_id: str
    hour: datetime
    message_count: int = Field(ge=1, le=1000000)


class ActivityBatch(BaseModel):
    batch_id: UUID
    events: list[ActivityBatchItem] = Field(
        min_length=1,
        max_length=5000
    )


@app.post(
    "/discord/activity/batch",
    dependencies=[Depends(authenticate)]
)
def record_activity_batch(batch: ActivityBatch):

    allowed_guild = os.getenv("DISCORD_GUILD_ID")

    records = []

    for event in batch.events:

        if event.guild_id != allowed_guild:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized guild"
            )

        if event.hour.tzinfo is None:
            raise HTTPException(
                status_code=422,
                detail="Timestamp must include timezone"
            )

        hour = event.hour.astimezone(
            timezone.utc
        ).replace(
            minute=0,
            second=0,
            microsecond=0
        ).isoformat()

        records.append((
            event.guild_id,
            event.channel_id,
            hour,
            event.message_count
        ))

    with sqlite3.connect(DB_PATH) as db:

        result = db.execute("""
            INSERT OR IGNORE INTO processed_batches
            (batch_id)
            VALUES (?)
        """, (str(batch.batch_id),))

        if result.rowcount == 0:
            return {"status": "already_processed"}

        db.executemany("""
            INSERT INTO discord_activity
            (guild_id, channel_id, hour, message_count)
            VALUES (?, ?, ?, ?)

            ON CONFLICT(guild_id, channel_id, hour)
            DO UPDATE SET message_count =
                message_count + excluded.message_count
        """, records)

    return {
        "status": "recorded",
        "records": len(records),
        "messages": sum(
            event.message_count for event in batch.events
        )
    }
