import math
import statistics


QUALITY_LEVELS = (
    "reliable",
    "partial",
    "insufficient",
    "unknown"
)


def summarize_observations(series):

    observations = series["observations"]

    quality_counts = {
        quality: 0
        for quality in QUALITY_LEVELS
    }

    reliable_values = []

    reliable_observations = []

    recorded_count = 0

    for observation in observations:

        quality = observation["quality"]

        if quality not in quality_counts:

            raise ValueError(
                "Unsupported observation quality."
            )

        quality_counts[quality] += 1

        value = observation["value"]

        if value is None:

            continue

        if not math.isfinite(value):

            raise ValueError(
                "Non-finite observation value."
            )

        recorded_count += 1

        if quality == "reliable":

            reliable_values.append(value)

            reliable_observations.append(
                observation
            )

    total_count = len(observations)

    reliable_count = len(reliable_values)

    result = {
        "observation_type": series["observation_type"],
        "unit": series["unit"],
        "total_count": total_count,
        "recorded_count": recorded_count,
        "missing_count": total_count - recorded_count,
        "reliable_count": reliable_count,
        "quality_counts": quality_counts,
        "reliable_percentage": (
            reliable_count / total_count * 100
            if total_count
            else 0.0
        ),
        "total": None,
        "mean": None,
        "median": None,
        "standard_deviation": None,
        "minimum": None,
        "maximum": None,
        "peak_timestamp": None
    }

    if not reliable_values:

        return result

    result["mean"] = statistics.mean(
        reliable_values
    )

    result["median"] = statistics.median(
        reliable_values
    )

    result["standard_deviation"] = (
        statistics.pstdev(reliable_values)
    )

    result["minimum"] = min(
        reliable_values
    )

    result["maximum"] = max(
        reliable_values
    )

    if series["observation_type"] == "message_count":

        result["total"] = sum(
            reliable_values
        )

    peak = max(
        reliable_observations,
        key=lambda observation: observation["value"]
    )

    result["peak_timestamp"] = peak["timestamp"]

    return result
