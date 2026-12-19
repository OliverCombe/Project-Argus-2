
import io
import statistics
from datetime import datetime

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.dates as mdates


def analyze_activity(timeline):

    counts = [
        item["messages"] for item in timeline
    ]

    peak = max(
        timeline,
        key=lambda item: item["messages"]
    )

    return {
        "total": sum(counts),
        "mean": statistics.mean(counts),
        "median": statistics.median(counts),
        "standard_deviation": statistics.pstdev(counts),
        "peak_messages": peak["messages"],
        "peak_time": (
            peak["timestamp"] if peak["messages"] else None
        )
    }


def generate_activity_chart(timeline, period):

    timestamps = [
        datetime.fromisoformat(item["timestamp"])
        for item in timeline
    ]

    counts = [
        item["messages"] for item in timeline
    ]

    fig, ax = plt.subplots(figsize=(12, 5))

    fig.patch.set_facecolor("#111827")
    ax.set_facecolor("#111827")

    ax.plot(
        timestamps,
        counts,
        color="#60A5FA",
        linewidth=1.5
    )

    ax.fill_between(
        timestamps,
        counts,
        color="#60A5FA",
        alpha=0.15
    )

    ax.set_title(
        f"ARGUS | Activity Trends ({period})",
        color="white",
        fontsize=16,
        pad=20
    )

    ax.set_ylabel("Messages per hour", color="white")
    ax.set_xlabel("Time (UTC)", color="white")

    ax.tick_params(colors="#9CA3AF")
    ax.grid(alpha=0.15)

    ax.set_ylim(bottom=0)

    for spine in ax.spines.values():
        spine.set_color("#374151")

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
        dpi=150,
        facecolor=fig.get_facecolor()
    )

    plt.close(fig)

    buffer.seek(0)

    return buffer
