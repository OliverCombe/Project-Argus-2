
import io
import statistics
from datetime import datetime

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from rendering import CHART_LOCK


def analyze_activity(timeline):

    reliable = [
        item for item in timeline
        if item["quality"] == "reliable"
    ]

    counts = [
        item["messages"] for item in reliable
    ]

    total_hours = len(timeline)

    quality_counts = {
        quality: sum(
            item["quality"] == quality
            for item in timeline
        )
        for quality in (
            "reliable",
            "partial",
            "insufficient",
            "unknown"
        )
    }

    peak = max(
        reliable,
        key=lambda item: item["messages"],
        default=None
    )

    return {
        "total": sum(
            item["messages"] for item in timeline
        ),

        "reliable_total": sum(counts),

        "mean": (
            statistics.mean(counts)
            if counts else None
        ),

        "median": (
            statistics.median(counts)
            if counts else None
        ),

        "standard_deviation": (
            statistics.pstdev(counts)
            if counts else None
        ),

        "peak_messages": (
            peak["messages"] if peak else None
        ),

        "peak_time": (
            peak["timestamp"]
            if peak and peak["messages"] > 0
            else None
        ),

        "total_hours": total_hours,

        "reliable_hours": len(reliable),

        "reliable_percentage": (
            len(reliable) / total_hours * 100
            if total_hours else 0
        ),

        "quality_counts": quality_counts
    }


def _generate_activity_chart(timeline, period):

    timestamps = [
        datetime.fromisoformat(item["timestamp"])
        for item in timeline
    ]

    reliable_counts = [
        item["messages"]
        if item["quality"] == "reliable"
        else float("nan")
        for item in timeline
    ]

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(
        timestamps,
        reliable_counts,
        marker=".",
        linewidth=1.5,
        label="Reliable observations"
    )

    for quality, marker in (
        ("partial", "^"),
        ("insufficient", "x"),
        ("unknown", "s")
    ):

        observations = [
            item for item in timeline
            if item["quality"] == quality
        ]

        if observations:

            ax.scatter(
                [
                    datetime.fromisoformat(
                        item["timestamp"]
                    )
                    for item in observations
                ],
                [
                    item["messages"]
                    for item in observations
                ],
                marker=marker,
                alpha=0.6,
                label=quality.capitalize()
            )

    ax.set_title(
        f"ARGUS | Coverage-Aware Activity ({period})"
    )

    ax.set_ylabel("Recorded messages per hour")
    ax.set_xlabel("Time (UTC)")
    ax.set_ylim(bottom=0)

    ax.grid(alpha=0.15)
    ax.legend()

    locator = mdates.AutoDateLocator()

    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(locator)
    )

    fig.autofmt_xdate()
    fig.tight_layout()

    buffer = io.BytesIO()

    fig.savefig(
        buffer,
        format="png",
        dpi=150
    )

    plt.close(fig)
    buffer.seek(0)

    return buffer

def generate_activity_chart(timeline, period):

    with CHART_LOCK:

        return _generate_activity_chart(
            timeline,
            period
        )
