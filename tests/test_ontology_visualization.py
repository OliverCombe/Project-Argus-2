import math
from datetime import timezone

import matplotlib.pyplot as plt
import pytest

from ontology.visualization import (
    build_quality_series,
    generate_observation_chart,
    prepare_chart_data,
)


@pytest.fixture
def series():

    return {
        "observation_type": "message_count",
        "unit": "messages",
        "period": "24h",
        "interval": "1h",
        "observations": [
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "value": 100,
                "quality": "reliable",
                "coverage": 1.0
            },
            {
                "timestamp": "2026-01-01T01:00:00+00:00",
                "value": 50,
                "quality": "partial",
                "coverage": 0.75
            },
            {
                "timestamp": "2026-01-01T02:00:00+00:00",
                "value": 10,
                "quality": "insufficient",
                "coverage": 0.2
            },
            {
                "timestamp": "2026-01-01T03:00:00+00:00",
                "value": None,
                "quality": "unknown",
                "coverage": 0.0
            }
        ]
    }


@pytest.fixture
def result(series):

    return {
        "object": {
            "object_id": "synthetic-server",
            "name": "Synthetic Server",
            "object_type": "server",
            "platform": "discord"
        },
        "series": series
    }


def test_prepare_observation_count(series):

    observations = prepare_chart_data(series)

    assert len(observations) == 4


def test_timestamp_timezone(series):

    observations = prepare_chart_data(series)

    assert observations[0]["timestamp"].tzinfo == (
        timezone.utc
    )


def test_timestamp_sorting(series):

    series["observations"].reverse()

    observations = prepare_chart_data(series)

    assert observations[0]["value"] == 100


def test_missing_value_preserved(series):

    observations = prepare_chart_data(series)

    assert observations[3]["value"] is None


def test_zero_value_preserved(series):

    series["observations"][0]["value"] = 0

    observations = prepare_chart_data(series)

    assert observations[0]["value"] == 0


def test_quality_series_reliable(series):

    observations = prepare_chart_data(series)

    _, values = build_quality_series(observations)

    assert values["reliable"][0] == 100

    assert math.isnan(values["reliable"][1])


def test_quality_series_partial(series):

    observations = prepare_chart_data(series)

    _, values = build_quality_series(observations)

    assert values["partial"][1] == 50


def test_quality_series_insufficient(series):

    observations = prepare_chart_data(series)

    _, values = build_quality_series(observations)

    assert values["insufficient"][2] == 10


def test_missing_observation_is_gap(series):

    observations = prepare_chart_data(series)

    _, values = build_quality_series(observations)

    for quality in values:

        assert math.isnan(values[quality][3])


def test_quality_series_lengths(series):

    observations = prepare_chart_data(series)

    timestamps, values = build_quality_series(
        observations
    )

    for quality in values:

        assert len(values[quality]) == len(timestamps)


def test_invalid_observation_type(series):

    series["observation_type"] = "unsupported"

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_invalid_quality(series):

    series["observations"][0]["quality"] = (
        "unsupported"
    )

    with pytest.raises(ValueError):

        prepare_chart_data(series)


@pytest.mark.parametrize(
    "value",
    [
        -1,
        float("nan"),
        float("inf"),
        float("-inf")
    ]
)
def test_invalid_observation_values(series, value):

    series["observations"][0]["value"] = value

    with pytest.raises(ValueError):

        prepare_chart_data(series)


@pytest.mark.parametrize(
    "coverage",
    [
        -0.1,
        1.1,
        float("nan"),
        float("inf")
    ]
)
def test_invalid_coverage(series, coverage):

    series["observations"][0]["coverage"] = coverage

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_invalid_coverage_measurement(series):

    series["observation_type"] = (
        "collection_coverage"
    )

    series["observations"][0]["value"] = 1.1

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_naive_timestamp(series):

    series["observations"][0]["timestamp"] = (
        "2026-01-01T00:00:00"
    )

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_duplicate_timestamp(series):

    series["observations"][1]["timestamp"] = (
        series["observations"][0]["timestamp"]
    )

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_observation_limit(series):

    series["observations"] = [
        series["observations"][0].copy()
        for _ in range(721)
    ]

    with pytest.raises(ValueError):

        prepare_chart_data(series)


def test_generate_png(result):

    with generate_observation_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_chart_buffer_position(result):

    with generate_observation_chart(result) as chart:

        assert chart.tell() == 0


def test_chart_nonempty(result):

    with generate_observation_chart(result) as chart:

        assert len(chart.getvalue()) > 1000


def test_chart_closes_figure(result):

    existing = set(plt.get_fignums())

    with generate_observation_chart(result):

        pass

    assert set(plt.get_fignums()) == existing


def test_empty_chart(result):

    result["series"]["observations"] = []

    with generate_observation_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_all_missing_chart(result):

    for observation in result["series"]["observations"]:

        observation["value"] = None

    with generate_observation_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_coverage_chart(result):

    result["series"]["observation_type"] = (
        "collection_coverage"
    )

    result["series"]["unit"] = "ratio"

    for observation in result["series"]["observations"]:

        observation["value"] = observation["coverage"]

    with generate_observation_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_repeated_chart_generation(result):

    existing = set(plt.get_fignums())

    for _ in range(3):

        with generate_observation_chart(result) as chart:

            assert len(chart.getvalue()) > 1000

    assert set(plt.get_fignums()) == existing

def test_permanent_quality_legend(
    result,
    monkeypatch
):

    from matplotlib.figure import Figure

    original_legend = Figure.legend

    captured_labels = []

    def capture_legend(self, *args, **kwargs):

        captured_labels.extend(
            handle.get_label()
            for handle in kwargs["handles"]
        )

        return original_legend(
            self,
            *args,
            **kwargs
        )

    monkeypatch.setattr(
        Figure,
        "legend",
        capture_legend
    )

    result["series"]["observations"] = []

    with generate_observation_chart(result):

        pass

    assert captured_labels == [
        "Reliable",
        "Partial",
        "Insufficient",
        "Unknown"
    ]
