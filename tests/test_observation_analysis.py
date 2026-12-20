import pytest

from ontology.analysis import summarize_observations


@pytest.fixture
def series():

    return {
        "observation_type": "message_count",
        "unit": "messages",
        "observations": [
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "value": 10,
                "quality": "reliable"
            },
            {
                "timestamp": "2026-01-01T01:00:00+00:00",
                "value": 20,
                "quality": "reliable"
            },
            {
                "timestamp": "2026-01-01T02:00:00+00:00",
                "value": 30,
                "quality": "reliable"
            },
            {
                "timestamp": "2026-01-01T03:00:00+00:00",
                "value": 100,
                "quality": "partial"
            },
            {
                "timestamp": "2026-01-01T04:00:00+00:00",
                "value": None,
                "quality": "unknown"
            }
        ]
    }


def test_total_count(series):

    result = summarize_observations(series)

    assert result["total_count"] == 5


def test_recorded_count(series):

    result = summarize_observations(series)

    assert result["recorded_count"] == 4


def test_missing_count(series):

    result = summarize_observations(series)

    assert result["missing_count"] == 1


def test_reliable_count(series):

    result = summarize_observations(series)

    assert result["reliable_count"] == 3


def test_quality_counts(series):

    result = summarize_observations(series)

    assert result["quality_counts"] == {
        "reliable": 3,
        "partial": 1,
        "insufficient": 0,
        "unknown": 1
    }


def test_reliable_percentage(series):

    result = summarize_observations(series)

    assert result["reliable_percentage"] == 60


@pytest.mark.parametrize(
    "metric, expected",
    [
        ("total", 60),
        ("mean", 20),
        ("median", 20),
        ("minimum", 10),
        ("maximum", 30),
        ("standard_deviation", 8.164965809)
    ]
)
def test_statistical_metrics(
    series,
    metric,
    expected
):

    result = summarize_observations(series)

    assert result[metric] == pytest.approx(
        expected
    )


def test_peak_timestamp(series):

    result = summarize_observations(series)

    assert result["peak_timestamp"] == (
        "2026-01-01T02:00:00+00:00"
    )


def test_partial_values_excluded(series):

    result = summarize_observations(series)

    assert result["maximum"] != 100


def test_no_reliable_observations(series):

    for observation in series["observations"]:

        observation["quality"] = "partial"

    result = summarize_observations(series)

    assert result["reliable_count"] == 0

    assert result["mean"] is None

    assert result["total"] is None


def test_empty_series(series):

    series["observations"] = []

    result = summarize_observations(series)

    assert result["total_count"] == 0

    assert result["reliable_percentage"] == 0

    assert result["mean"] is None


def test_zero_is_valid(series):

    series["observations"] = [
        {
            "timestamp": "2026-01-01T00:00:00+00:00",
            "value": 0,
            "quality": "reliable"
        }
    ]

    result = summarize_observations(series)

    assert result["reliable_count"] == 1

    assert result["total"] == 0

    assert result["mean"] == 0


def test_missing_reliable_value(series):

    series["observations"][0]["value"] = None

    result = summarize_observations(series)

    assert result["reliable_count"] == 2

    assert result["mean"] == 25


def test_coverage_not_summed(series):

    series["observation_type"] = (
        "collection_coverage"
    )

    series["unit"] = "ratio"

    for observation in series["observations"]:

        if observation["value"] is not None:

            observation["value"] = 0.98

    result = summarize_observations(series)

    assert result["total"] is None

    assert result["mean"] == pytest.approx(0.98)


def test_invalid_quality(series):

    series["observations"][0]["quality"] = (
        "unsupported"
    )

    with pytest.raises(ValueError):

        summarize_observations(series)


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf")
    ]
)
def test_nonfinite_values(series, value):

    series["observations"][0]["value"] = value

    with pytest.raises(ValueError):

        summarize_observations(series)
