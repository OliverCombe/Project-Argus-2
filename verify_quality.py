"""Aggregate Discord collection quality over completed UTC hours."""
import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from statistics import median

from config import (
    DB_PATH,
    PARTIAL_COVERAGE_THRESHOLD,
    RELIABLE_COVERAGE_THRESHOLD,
    REPORTING_GUILDS,
    is_reporting_guild,
)

WINDOWS = {"24h": 24, "7d": 168, "30d": 720}


def summarize(rows):
    result = dict.fromkeys(
        ("reliable", "partial", "insufficient", "unknown", "quiet",
         "unverified_messages", "longest_gap", "invalid", "spikes"), 0
    )
    history = []
    gap = 0
    for count, beats in rows:
        if (type(count) is not int or count < 0 or type(beats) is not int
                or not 0 <= beats <= 60):
            result["invalid"] += 1
        elif beats / 60 >= RELIABLE_COVERAGE_THRESHOLD:
            result["reliable"] += 1
            result["quiet"] += int(count == 0)
            if len(history) >= 24:
                recent = history[-168:]
                center = median(recent)
                mad = median(abs(n - center) for n in recent)
                if count > center + max(20, 6 * 1.4826 * mad):
                    result["spikes"] += 1
            history.append(count)
            gap = 0
            continue
        else:
            if not beats:
                quality = "unknown"
            elif beats / 60 >= PARTIAL_COVERAGE_THRESHOLD:
                quality = "partial"
            else:
                quality = "insufficient"
            result[quality] += 1
            result["unverified_messages"] += count
        gap += 1
        result["longest_gap"] = max(result["longest_gap"], gap)
    result["mean"] = sum(history) / len(history) if history else None
    result["baseline_ready"] = len(history) >= 24
    return result


def report(path, period, now):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Database unavailable")
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=WINDOWS[period])
    hours = [(start + timedelta(hours=i)).isoformat() for i in range(WINDOWS[period])]
    reports = []
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        for guild in sorted(REPORTING_GUILDS):
            if not is_reporting_guild(guild):
                raise ValueError("Inconsistent scope")
            args = (str(guild), hours[0], end.isoformat())
            activity = dict(db.execute("""
                SELECT hour, CASE WHEN MIN(message_count)<0
                    OR MIN(typeof(message_count)='integer')=0 THEN -1
                    ELSE SUM(message_count) END
                FROM discord_activity WHERE guild_id=? AND hour>=? AND hour<?
                GROUP BY hour
            """, args))
            coverage = dict(db.execute("""
                SELECT hour, heartbeat_count FROM collection_coverage
                WHERE guild_id=? AND hour>=? AND hour<?
            """, args))
            if (activity.keys() | coverage.keys()).difference(hours):
                raise ValueError("Noncanonical UTC hour")
            reports.append(summarize(
                (activity.get(hour, 0), coverage.get(hour, 0)) for hour in hours
            ))
    return reports


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--period", choices=WINDOWS, default="24h")
    period = parser.parse_args().period
    try:
        results = report(DB_PATH, period, datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("INCOMPLETE quality audit:", type(exc).__name__)
        return 2
    if not results:
        print("INCOMPLETE: no reporting servers configured.")
        return 2
    for i, r in enumerate(results, 1):
        mean = "N/A" if r["mean"] is None else f"{r['mean']:.2f}"
        print(f"Server {i} | reliable {r['reliable']}/{WINDOWS[period]} | "
              f"partial {r['partial']} | insufficient {r['insufficient']} | "
              f"unknown {r['unknown']} | invalid {r['invalid']}")
        print(f"  Quiet reliable hours: {r['quiet']} | reliable mean: {mean} | "
              f"longest non-reliable stretch: {r['longest_gap']} h")
        print(f"  Messages outside reliable hours: {r['unverified_messages']} | "
              f"spikes: {r['spikes']} | 24 reliable observations: {r['baseline_ready']}")
    if any(r["invalid"] or r["spikes"] for r in results):
        print("REVIEW: invalid observations or possible spikes.")
        return 1
    print("Report complete. Check coverage before using the averages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
