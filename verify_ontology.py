"""Compare authorized Discord telemetry and ontology in one read transaction."""
import sqlite3
from contextlib import closing

from config import ALLOWED_GUILDS, DB_PATH, REPORTING_GUILDS
from verify_integrity import graph_checks


def audit(path, allowed, reporting):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid database path.")
    allowed = {str(g) for g in allowed}
    reporting = {str(g) for g in reporting}
    issues = set()
    if not reporting <= allowed:
        issues.add("reporting outside monitoring scope")
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        graph_checks(db, issues)
        if db.execute("PRAGMA foreign_key_check(ontology_relationships)").fetchone():
            issues.add("dangling relationship")
        if db.execute("""
            SELECT 1 FROM ontology_objects GROUP BY platform, object_type, external_id
            HAVING COUNT(*) > 1 LIMIT 1
        """).fetchone():
            issues.add("duplicate ontology identity")
        objects = {}
        for kind, external in db.execute("""
            SELECT object_type, external_id FROM ontology_objects WHERE platform='discord'
        """):
            objects.setdefault(kind, set()).add(external)
        if objects.get("platform") != {"discord"}:
            issues.add("missing or unexpected Discord platform")
        if objects.get("data_source") != {"discord_activity_collector"}:
            issues.add("missing or unexpected activity collector")
        servers = objects.get("server", set())
        if servers - allowed:
            issues.add("server outside monitoring scope")
        if allowed - servers:
            issues.add("monitored server missing from graph")
        owners = dict(db.execute("""
            SELECT c.external_id, s.external_id FROM ontology_objects c
            JOIN ontology_relationships r ON r.target_id=c.object_id
            JOIN ontology_objects s ON s.object_id=r.source_id
            WHERE c.platform='discord' AND c.object_type='channel'
            AND r.relationship_type='contains'
            AND s.platform='discord' AND s.object_type='server'
        """))
        observed = {}
        for guild, channel in db.execute(
            "SELECT DISTINCT guild_id, channel_id FROM discord_activity"
        ):
            if guild not in allowed:
                issues.add("activity outside monitoring scope")
            if observed.setdefault(channel, guild) != guild:
                issues.add("channel observed under multiple servers")
            if channel not in owners:
                issues.add("activity channel missing from graph")
            elif owners[channel] != guild:
                issues.add("activity disagrees with graph ownership")
    return issues


def main():
    try:
        issues = audit(DB_PATH, ALLOWED_GUILDS, REPORTING_GUILDS)
    except (sqlite3.Error, ValueError, OSError) as exc:
        print("INCOMPLETE ontology audit:", type(exc).__name__)
        return 2
    for issue in sorted(issues):
        print("REVIEW:", issue)
    if not issues:
        print("PASS: Discord ontology and retained activity agree.")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
