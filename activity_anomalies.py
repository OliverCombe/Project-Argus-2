"""Screen the latest complete UTC hour for upward server activity spikes."""

import sqlite3
from datetime import datetime, timezone
from math import ceil

from activity_baseline import report
from config import DB_PATH


def thresholds(model):
    """Heuristic inclusive thresholds, not calibrated probabilities."""
    center = model["median"]
    if model["mad"] > 0:
        scale = 1.4826 * model["mad"]
        method = "median and scaled MAD"
    else:
        # Sparse histories can have both a zero median and routine bursts.
        scale = max(0, (model["intensity"] or 0) - center)
        method = "zero MAD: active-hour mean and minimum increases"
    elevated = ceil(center + max(5, 3 * scale))
    anomalous = ceil(center + max(10, 6 * scale))
    return elevated, anomalous, method


def classify(model, actual):
    if actual is not None and (type(actual) is not int or actual < 0):
        raise ValueError("Invalid observation")
    reasons = []
    if actual is None:
        reasons.append("target hour lacks reliable coverage")
    if model is None:
        reasons.append(
            "no eligible history (24-hour fallback needs 20 reliable prior hours)"
        )
    if reasons:
        return "INSUFFICIENT_DATA", " / ".join(reasons)
    elevated, anomalous, method = thresholds(model)
    if actual >= anomalous:
        status = "ANOMALOUS"
    elif actual >= elevated:
        status = "ELEVATED"
    else:
        status = "NORMAL"
    return status, (
        f"{model['source']} | reliable {model['n']}/{model['slots']} | {method}"
        f" | elevated >= {elevated} | anomalous >= {anomalous}"
    )


def main():
    try:
        target, rows = report(DB_PATH, datetime.now(timezone.utc))
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(
            "INCOMPLETE |", type(exc).__name__, "| Check database and reporting scope."
        )
        return 2
    print("Upward activity screening | UTC hour starting", target.isoformat())
    for index, (model, actual) in enumerate(rows, 1):
        status, explanation = classify(model, actual)
        count = "unavailable" if actual is None else actual
        print(f"Server {index} | {status} | messages {count}")
        print(" ", explanation)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
