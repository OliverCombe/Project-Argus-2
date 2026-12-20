import math
from datetime import datetime, timezone
from io import BytesIO
from threading import Lock

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Patch

from matplotlib.ticker import PercentFormatter, MaxNLocator


CHART_LOCK = Lock()


QUALITY_COLORS = {
    "reliable": "#3498DB",
    "partial": "#F39C12",
    "insufficient": "#E74C3C",
    "unknown": "#95A5A6"
}


QUALITY_LABELS = {
    "reliable": "Reliable",
    "partial": "Partial",
    "insufficient": "Insufficient",
    "unknown": "Unknown"
}


OBSERVATION_LABELS = {
    "message_count": "Message Count",
    "collection_coverage": "Collection Coverage"
}


MAX_OBSERVATIONS = 720

def prepare_chart_data(series):

    observation_type = series["observation_type"]

    if observation_type not in OBSERVATION_LABELS:

        raise ValueError(
            "Unsupported observation type."
        )

    observations = series["observations"]

    if len(observations) > MAX_OBSERVATIONS:

        raise ValueError(
            "Observation series exceeds chart limit."
        )

    prepared = []

    for observation in observations:

        timestamp = datetime.fromisoformat(
            observation["timestamp"].replace(
                "Z",
                "+00:00"
            )
        )

        if timestamp.tzinfo is None:

            raise ValueError(
                "Observation timestamp must be timezone-aware."
            )

        timestamp = timestamp.astimezone(
            timezone.utc
        )

        quality = observation["quality"]

        if quality not in QUALITY_COLORS:

            raise ValueError(
                "Unsupported observation quality."
            )

        value = observation["value"]

        if value is not None:

            if not math.isfinite(value):

                raise ValueError(
                    "Non-finite observation value."
                )

            if value < 0:

                raise ValueError(
                    "Negative observation value."
                )

            if (
                observation_type == "collection_coverage"
                and value > 1
            ):

                raise ValueError(
                    "Coverage exceeds valid range."
                )

        coverage = observation["coverage"]

        if (
            not math.isfinite(coverage)
            or not 0 <= coverage <= 1
        ):

            raise ValueError(
                "Invalid collection coverage."
            )

        prepared.append({
            "timestamp": timestamp,
            "value": value,
            "quality": quality,
            "coverage": coverage
        })

    prepared.sort(
        key=lambda item: item["timestamp"]
    )

    timestamps = [
        item["timestamp"]
        for item in prepared
    ]

    if len(set(timestamps)) != len(timestamps):

        raise ValueError(
            "Duplicate observation timestamps."
        )

    return prepared

def build_quality_series(observations):

    timestamps = [
        item["timestamp"]
        for item in observations
    ]

    quality_series = {
        quality: []
        for quality in QUALITY_COLORS
    }

    for observation in observations:

        for quality in QUALITY_COLORS:

            if (
                observation["quality"] == quality
                and observation["value"] is not None
            ):

                value = observation["value"]

            else:

                value = float("nan")

            quality_series[quality].append(
                value
            )

    return timestamps, quality_series

def generate_observation_chart(result):

    obj = result["object"]

    series = result["series"]

    observations = prepare_chart_data(
        series
    )

    observation_type = series[
        "observation_type"
    ]

    observation_label = OBSERVATION_LABELS[
        observation_type
    ]

    timestamps, quality_series = (
        build_quality_series(observations)
    )

    with CHART_LOCK:

        fig, axes = plt.subplots(
            2,
            1,
            figsize=(12, 7),
            sharex=True,
            gridspec_kw={
                "height_ratios": [3, 1]
            }
        )

        try:

            activity_axis = axes[0]

            coverage_axis = axes[1]

            fig.suptitle(
                f"ARGUS | {obj['name'][:100]}",
                fontsize=15,
                fontweight="bold"
            )

            activity_axis.set_title(
                f"{observation_label} — "
                f"{series['period']}",
                fontsize=11
            )

            plotted = False

            for quality, values in quality_series.items():

                if not any(
                    math.isfinite(value)
                    for value in values
                ):

                    continue

                activity_axis.plot(
                    timestamps,
                    values,
                    color=QUALITY_COLORS[quality],
                    label=QUALITY_LABELS[quality],
                    linewidth=1.4,
                    marker=".",
                    markersize=4
                )

                plotted = True

            if not plotted:

                activity_axis.text(
                    0.5,
                    0.5,
                    "No recorded measurements",
                    transform=activity_axis.transAxes,
                    horizontalalignment="center",
                    verticalalignment="center"
                )

            if observation_type == "collection_coverage":

                activity_axis.yaxis.set_major_formatter(
                    PercentFormatter(xmax=1)
                )

                activity_axis.set_ylim(
                    0,
                    1.05
                )

                activity_axis.set_ylabel(
                    "Coverage"
                )

            else:

                activity_axis.set_ylabel(
                    "Messages"
                )

                activity_axis.yaxis.set_major_locator(
                    MaxNLocator(integer=True)
                )

                activity_axis.set_ylim(
                    bottom=0
                )

            activity_axis.grid(
                alpha=0.2
            )

            coverage_values = [
                item["coverage"]
                for item in observations
            ]

            if timestamps:

                coverage_axis.bar(
                    timestamps,
                    coverage_values,
                    width=0.035,
                    color=[
                        QUALITY_COLORS[item["quality"]]
                        for item in observations
                    ]
                )

            else:

                coverage_axis.text(
                    0.5,
                    0.5,
                    "No coverage observations",
                    transform=coverage_axis.transAxes,
                    horizontalalignment="center",
                    verticalalignment="center"
                )

            coverage_axis.set_ylabel(
                "Coverage"
            )

            coverage_axis.set_ylim(
                0,
                1.05
            )

            coverage_axis.yaxis.set_major_formatter(
                PercentFormatter(xmax=1)
            )

            coverage_axis.grid(
                alpha=0.2
            )

            coverage_axis.set_xlabel(
                "Time (UTC)"
            )

            if timestamps:

                locator = mdates.AutoDateLocator(
                    minticks=3,
                    maxticks=9,
                    tz=timezone.utc
                )

                formatter = mdates.ConciseDateFormatter(
                    locator,
                    tz=timezone.utc
                )

                coverage_axis.xaxis.set_major_locator(
                    locator
                )

                coverage_axis.xaxis.set_major_formatter(
                    formatter
                )

            fig.text(
                0.5,
                0.015,
                (
                    "Completed hours only. "
                ),
                horizontalalignment="center",
                fontsize=8
            )

            legend_handles = [
                Patch(
                    facecolor=QUALITY_COLORS[quality],
                    label=QUALITY_LABELS[quality]
                )
                for quality in QUALITY_COLORS
            ]

            fig.legend(
                handles=legend_handles,
                title="Collection Quality",
                loc="lower center",
                bbox_to_anchor=(0.5, 0.045),
                ncol=4,
                frameon=True,
                fontsize=9,
                title_fontsize=9
            )

            fig.tight_layout(
                rect=[0, 0.15, 1, 0.95]
            )

            buffer = BytesIO()

            fig.savefig(
                buffer,
                format="png",
                dpi=140,
                bbox_inches="tight"
            )

            buffer.seek(0)

            return buffer

        finally:

            plt.close(fig)
