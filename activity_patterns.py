"""Describe hourly and weekday activity across complete UTC days."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from compare_activity import MIN_PERCENT, observations
from config import DB_PATH, REPORTING_GUILDS, is_reporting_guild

DAYS = {"7d": 7, "28d": 28}
WEEK = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def group(rows, minimum):
    valid = [(day, n) for day, n in rows if n is not None]
    active = sum(n > 0 for _, n in valid)
    total = sum(n for _, n in valid)
    dates = len({day for day, _ in valid})
    count = len(valid)
    return {
        "n": count,
        "possible": len(rows),
        "dates": dates,
        "total": total,
        "active": active,
        "rate": active / count if count else None,
        "intensity": total / active if active else None,
        "mean": total / count if count else None,
        "ready": dates >= minimum and count * 100 >= MIN_PERCENT * len(rows),
    }


def profile(start, values):
    hourly = [[] for _ in range(24)]
    weekdays = [[] for _ in WEEK]
    for i, value in enumerate(values):
        stamp = start + timedelta(hours=i)
        row = (stamp.date(), value)
        hourly[stamp.hour].append(row)
        weekdays[stamp.weekday()].append(row)
    return ([group(rows, 7) for rows in hourly], [group(rows, 3) for rows in weekdays])


def report(path, period, now):
    if now.utcoffset() is None or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid date or database")
    guilds = sorted(REPORTING_GUILDS)
    if not guilds or not all(is_reporting_guild(g) for g in guilds):
        raise ValueError("Invalid reporting scope")
    end = now.astimezone(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = end - timedelta(days=DAYS[period])
    hours = [(start + timedelta(hours=i)).isoformat() for i in range(24 * DAYS[period])]
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        return (
            start,
            end,
            [profile(start, observations(db, g, hours, end)) for g in guilds],
        )


def display(labels, rows, details):
    eligible = [r for r in rows if r["ready"]]
    print(f"  Coverage criteria met: {len(eligible)}/{len(rows)} groups")
    if details:
        print("  UTC    hours  dates    active   msg/hour   msg/active hour")
        for name, r in zip(labels, rows):
            ratio = f"{r['n']}/{r['possible']}"
            active = f"{r['rate']:.1%}" if r["n"] else "-"
            mean = f"{r['mean']:.2f}" if r["n"] else "-"
            intensity = f"{r['intensity']:.2f}" if r["active"] else "-"
            suffix = "" if r["ready"] else "  limited"
            print(
                f"  {name:<5} {ratio:>6} {r['dates']:>5} {active:>9} {mean:>10} {intensity:>17}{suffix}"
            )
    if len(eligible) != len(rows):
        print("  Peak withheld until every group meets coverage criteria.")
    else:
        peak = max(r["mean"] for r in rows)
        winners = [label for label, r in zip(labels, rows) if r["mean"] == peak]
        if len(winners) == len(rows):
            print("  All groups have the same mean.")
        else:
            print(
                f"  Highest observed mean: {', '.join(winners)} ({peak:.2f} messages/hour)"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=DAYS, default="7d")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    try:
        start, end, results = report(DB_PATH, args.period, datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("INCOMPLETE |", type(exc).__name__)
        return 2
    print(f"Complete UTC days: {start.date()} to {end.date()} (exclusive)")
    for i, (hours, days) in enumerate(results, 1):
        n = sum(r["n"] for r in hours)
        active = sum(r["active"] for r in hours)
        total = sum(r["total"] for r in hours)
        print(
            f"Server {i} | reliable {n}/{DAYS[args.period] * 24} | active {active} | messages {total}"
        )
        if not n:
            print("  No reliable observations.")
            continue
        intensity = f"{total / active:.2f}" if active else "N/A"
        print(f"  Active hours {active / n:.1%} | messages per active hour {intensity}")
        print("Hour of day (UTC)")
        display([f"{h:02}:00" for h in range(24)], hours, args.details)
        print("Weekday (UTC)")
        display(WEEK, days, args.details)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
