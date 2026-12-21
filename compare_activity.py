"""Compare adjacent completed UTC windows using only reliably observed hour pairs."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from statistics import median

from config import (
    DB_PATH,
    RELIABLE_COVERAGE_THRESHOLD,
    REPORTING_GUILDS,
    is_reporting_guild,
)

WINDOWS = {"24h": 24, "7d": 168}
MIN_PERCENT = 80


def compare(previous, recent):
    if not previous or len(previous) != len(recent):
        raise ValueError("Expected two equal, nonempty windows")
    pairs = []
    for a, b in zip(previous, recent):
        for value in (a, b):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Invalid hourly count")
        if a is not None and b is not None:
            pairs.append((a, b))
    n = len(pairs)
    required = (len(previous) * MIN_PERCENT + 99) // 100
    result = {"matched": n, "required": required, "ready": n >= required}
    if n:
        before = sum(a for a, _ in pairs)
        after = sum(b for _, b in pairs)
        result.update(
            previous=before,
            recent=after,
            mean_delta=(after - before) / n,
            median_delta=median(b - a for a, b in pairs),
            percent=100 * (after - before) / before
            if before and n >= required
            else None,
        )
    return result


def observations(db, guild, hours, end):
    args = (str(guild), hours[0], end.isoformat())
    counts = dict(
        db.execute(
            """
        SELECT hour, CASE WHEN MIN(typeof(message_count)='integer')=0
            OR MIN(message_count)<0 THEN -1 ELSE SUM(message_count) END
        FROM discord_activity WHERE guild_id=? AND hour>=? AND hour<?
        GROUP BY hour
    """,
            args,
        )
    )
    beats = dict(
        db.execute(
            """
        SELECT hour, heartbeat_count FROM collection_coverage
        WHERE guild_id=? AND hour>=? AND hour<?
    """,
            args,
        )
    )
    if (counts.keys() | beats.keys()).difference(hours):
        raise ValueError("Unexpected bucket")
    values = []
    for hour in hours:
        count, coverage = counts.get(hour, 0), beats.get(hour, 0)
        if (
            type(count) is not int
            or count < 0
            or type(coverage) is not int
            or not 0 <= coverage <= 60
        ):
            raise ValueError("Invalid activity or heartbeat count")
        values.append(count if coverage / 60 >= RELIABLE_COVERAGE_THRESHOLD else None)
    return values


def report(path, period, now):
    if now.utcoffset() is None or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid time or database")
    if not REPORTING_GUILDS or not all(is_reporting_guild(g) for g in REPORTING_GUILDS):
        raise ValueError("Check reporting scope")
    size = WINDOWS[period]
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hours = [(end - timedelta(hours=i)).isoformat() for i in range(2 * size, 0, -1)]
    results = []
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        for guild in sorted(REPORTING_GUILDS):
            values = observations(db, guild, hours, end)
            results.append(compare(values[:size], values[size:]))
    return end, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=WINDOWS, default="24h")
    period = parser.parse_args().period
    try:
        end, results = report(DB_PATH, period, datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(
            "INCOMPLETE |",
            type(exc).__name__,
            "| Run verify_quality.py and check reporting scope.",
        )
        return 2
    print(f"Adjacent {period} windows ending {end.isoformat()} (exclusive)")
    for i, row in enumerate(results, 1):
        print(
            f"Server {i} | matched {row['matched']}/{WINDOWS[period]} | required {row['required']}"
        )
        if not row["ready"]:
            print("  Insufficient matched hours for trend reporting.")
        if not row["matched"]:
            continue
        print(f"  Matched messages only: {row['previous']} -> {row['recent']}")
        if row["ready"]:
            change = row["percent"]
            label = "N/A (zero baseline)" if change is None else f"{change:+.1f}%"
            print(
                f"  Change: {label} | mean hourly difference: {row['mean_delta']:+.2f}"
                f" | median hourly difference: {row['median_delta']:+.2f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
