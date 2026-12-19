
import os
import sqlite3
import secrets

from pathlib import Path
from datetime import datetime, timezone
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
