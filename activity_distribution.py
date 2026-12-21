"""Describe hourly Discord message counts over completed, reliable UTC hours."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from statistics import mean, median, pstdev, pvariance, quantiles

from compare_activity import MIN_PERCENT, observations
from config import DB_PATH, REPORTING_GUILDS, is_reporting_guild

WINDOWS = {"24h": 24, "7d": 168, "30d": 720}


def summarize(hours):
    values = [x for x in hours if x is not None]
    if any(type(x) is not int or x < 0 for x in values):
        raise ValueError("Invalid count")
    n = len(values)
    result = {
        "n": n,
        "quiet": values.count(0),
        "total": sum(values),
        "required": (len(hours) * MIN_PERCENT + 99) // 100,
    }
    if not n:
        return result
    center = median(values)
    result.update(
        minimum=min(values), maximum=max(values), mean=mean(values), median=center
    )
    if n >= 2:
        p = quantiles(values, n=100, method="inclusive")
        result.update(
            q1=p[24],
            q3=p[74],
            p90=p[89],
            p95=p[94],
            iqr=p[74] - p[24],
            variance=pvariance(values),
            sd=pstdev(values),
            mad=median(abs(x - center) for x in values),
        )
    return result


def report(path, period, now):
    if now.utcoffset() is None or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid time or database")
    guilds = sorted(REPORTING_GUILDS)
    if not guilds or not all(is_reporting_guild(g) for g in guilds):
        raise ValueError("Check reporting scope")
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hours = [
        (end - timedelta(hours=i)).isoformat() for i in range(WINDOWS[period], 0, -1)
    ]
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        return end, [summarize(observations(db, g, hours, end)) for g in guilds]


def display(index, size, row):
    print(f"Server {index} | reliable {row['n']}/{size} | excluded {size - row['n']}")
    if not row["n"]:
        print("  No reliable observations.")
        return
    if row["n"] < row["required"]:
        print(f"  Limited coverage: below {MIN_PERCENT}%. Observed hours only.")
    print(
        f"  Messages {row['total']} | quiet hours {row['quiet']} | min {row['minimum']} | max {row['maximum']}"
    )
    print(f"  Mean {row['mean']:.2f} | median {row['median']:.2f}")
    if row["n"] < 2:
        print("  Need two reliable hours for spread and percentiles.")
        return
    print(
        f"  Population SD {row['sd']:.2f} | variance {row['variance']:.2f} | MAD {row['mad']:.2f}"
    )
    print(
        f"  P25 {row['q1']:.2f} | P75 {row['q3']:.2f} | IQR {row['iqr']:.2f} | P90 {row['p90']:.2f} | P95 {row['p95']:.2f}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=WINDOWS, default="24h")
    period = parser.parse_args().period
    try:
        end, rows = report(DB_PATH, period, datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(
            "INCOMPLETE |", type(exc).__name__, "| Check database and reporting scope."
        )
        return 2
    print(f"Hourly counts | {period} ending {end.isoformat()} (exclusive)")
    for index, row in enumerate(rows, 1):
        display(index, WINDOWS[period], row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
