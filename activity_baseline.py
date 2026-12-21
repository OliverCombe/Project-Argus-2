"""Read-only adaptive baselines for aggregate hourly Discord activity."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from activity_distribution import summarize
from compare_activity import observations
from config import DB_PATH, REPORTING_GUILDS, is_reporting_guild

LOOKBACK = 28 * 24


def baseline(history):
    """History is chronological, ending one hour before the target."""
    if len(history) != LOOKBACK:
        raise ValueError("Expected 28 days of hourly slots, including gaps")
    for source, sample in (
        ("same UTC hour / 28 days", history[::24]),
        ("same UTC hour / 14 days", history[-336::24]),
        ("all hours / 7 days", history[-168:]),
        ("provisional / 24 hours", history[-24:]),
    ):
        stats = summarize(sample)
        n = stats["n"]
        if n < stats["required"]:
            continue
        active = n - stats["quiet"]
        return {
            "source": source,
            "slots": len(sample),
            "n": n,
            "active": active,
            "frequency": active / n,
            "intensity": stats["total"] / active if active else None,
            "mean": stats["mean"],
            "median": stats["median"],
            "mad": stats["mad"],
        }
    return None


def report(path, now):
    if now.utcoffset() is None or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid time or database")
    guilds = sorted(REPORTING_GUILDS)
    if not guilds or not all(is_reporting_guild(g) for g in guilds):
        raise ValueError("Invalid reporting scope")
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    target = end - timedelta(hours=1)
    hours = [(target - timedelta(hours=i)).isoformat() for i in range(LOOKBACK, -1, -1)]
    rows = []
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        for guild in guilds:
            values = observations(db, guild, hours, end)
            rows.append((baseline(values[:-1]), values[-1]))
    return target, rows


def display(index, model, actual):
    observed = "unavailable" if actual is None else str(actual)
    print(f"Server {index} | observed messages: {observed}")
    if model is None:
        print("  Insufficient reliable history. No baseline selected.")
        return
    print(f"  {model['source']} | reliable {model['n']}/{model['slots']}")
    intensity = model["intensity"]
    label = "N/A" if intensity is None else f"{intensity:.2f}"
    print(
        f"  Active {model['active']}/{model['n']} ({model['frequency']:.1%}) | messages per active hour {label}"
    )
    print(
        f"  Mean {model['mean']:.2f} | median {model['median']:.2f} | MAD {model['mad']:.2f}"
    )
    if actual is not None:
        print(
            f"  Difference from historical mean: {actual - model['mean']:+.2f} messages"
        )


def main():
    try:
        target, rows = report(DB_PATH, datetime.now(timezone.utc))
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(
            "INCOMPLETE |", type(exc).__name__, "| Check database and reporting scope."
        )
        return 2
    print("Last completed UTC hour starting", target.isoformat())
    for index, (model, actual) in enumerate(rows, 1):
        display(index, model, actual)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
