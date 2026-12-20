"""Inspect each ARGUS database in a separate read-only transaction."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ontology.validation import ALLOWED_RELATIONSHIPS

MAIN = {
    "events": "event_id source event_type timestamp value",
    "discord_activity": "guild_id channel_id hour message_count",
    "processed_batches": "batch_id processed_at",
    "collection_coverage": "guild_id hour heartbeat_count",
    "collection_heartbeats": "guild_id minute",
    "maintenance_log": "maintenance_id timestamp activity_deleted coverage_deleted",
    "ontology_objects": "object_id object_type platform external_id name properties created_at updated_at",
    "ontology_relationships": "relationship_id source_id target_id relationship_type created_at",
}
QUEUE = {
    "queued_activity": "guild_id channel_id hour message_count",
    "pending_batches": "batch_id payload created_at",
}


def timestamp(value):
    return datetime.fromisoformat(value).utcoffset() is not None


def valid_batch(key, payload, created):
    try:
        batch = json.loads(payload)
        events = batch["events"]
        return (
            isinstance(key, str) and str(UUID(key)) == key == batch["batch_id"]
            and created == batch["created_at"] and timestamp(created)
            and isinstance(events, list) and 1 <= len(events) <= 5000
            and all(
                isinstance(event["guild_id"], str) and event["guild_id"]
                and isinstance(event["channel_id"], str) and event["channel_id"]
                and timestamp(event["hour"])
                and type(event["message_count"]) is int
                and 1 <= event["message_count"] <= 1_000_000
                for event in events
            )
        )
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return False


def graph_checks(db, issues):
    rows = db.execute("""
        SELECT o.object_type, o.platform, o.properties,
               p.object_type, p.platform, p.external_id, r.relationship_type
        FROM ontology_objects o
        LEFT JOIN ontology_relationships r ON r.target_id = o.object_id
        LEFT JOIN ontology_objects p ON r.source_id = p.object_id
    """)
    for kind, platform, raw, parent, origin, external, edge in rows:
        try:
            props = json.loads(raw)
            if not isinstance(props, dict):
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            issues.add("invalid object properties")
            props = {}
        if kind == "platform" and edge is None:
            continue
        if origin != platform or (parent, edge, kind) not in ALLOWED_RELATIONSHIPS:
            issues.add("invalid or missing ontology parent")
        if kind == "channel" and platform == "discord" and props.get("guild_id") != external:
            issues.add("channel ownership mismatch")
    if db.execute("""
        SELECT 1 FROM ontology_relationships
        WHERE relationship_type='contains'
        GROUP BY target_id HAVING count(*) > 1 LIMIT 1
    """).fetchone():
        issues.add("multiple ontology parents")


def inspect_db(path, queue=False, *, pre_ontology=False):
    issues = set()
    schema = QUEUE if queue else MAIN
    if pre_ontology:
        if queue:
            raise ValueError("Legacy main schema cannot apply to the queue.")
        schema = {k: v for k, v in MAIN.items() if not k.startswith("ontology_")}
    try:
        if path.is_symlink() or not path.is_file():
            return {"incomplete: missing or linked database"}
        uri = path.absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                issues.add("SQLite integrity check failed")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                issues.add("foreign key violation")
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            for table, required in schema.items():
                if table not in tables:
                    issues.add("missing table: " + table)
                else:
                    names = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
                    for name in set(required.split()) - names:
                        issues.add(f"missing column: {table}.{name}")
            if issues:
                return issues
            activity = "queued_activity" if queue else "discord_activity"
            if db.execute(
                f"SELECT 1 FROM {activity} WHERE typeof(message_count) != 'integer' "
                "OR message_count < 0 LIMIT 1"
            ).fetchone():
                issues.add("invalid activity count")
            if queue:
                for row in db.execute("SELECT batch_id,payload,created_at FROM pending_batches"):
                    if not valid_batch(*row):
                        issues.add("invalid pending batch")
            else:
                if db.execute("""
                    SELECT 1 FROM collection_coverage
                    WHERE typeof(heartbeat_count) != 'integer'
                    OR heartbeat_count NOT BETWEEN 0 AND 60 LIMIT 1
                """).fetchone():
                    issues.add("invalid coverage count")
                if not pre_ontology:
                    graph_checks(db, issues)
    except (sqlite3.Error, OSError) as exc:
        issues.add(f"incomplete: {type(exc).__name__}")
    return issues


def main():
    root = Path(__file__).resolve().parent
    failed = False
    for name, queue in (("argus.db", False), ("argus_queue.db", True)):
        issues = inspect_db(root / name, queue)
        if issues:
            failed = True
            for issue in sorted(issues):
                print("REVIEW", name, issue)
        else:
            print("PASS", name)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
