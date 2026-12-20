import pytest

from ontology.analysis import summarize_observations
from ontology.presentation import (
    build_observation_types_embed,
    build_observations_embed,
    format_measurement,
)


@pytest.fixture
def obj():

    return {
        "object_id": "server",
        "name": "Synthetic Server",
        "object_type": "server",
        "platform": "discord"
    }


@pytest.fixture
def result(obj):

    series = {
        "observation_type": "message_count",
        "unit": "messages",
        "period": "24h",
        "interval": "1h",
        "observations": [
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "value": 50,
                "quality": "reliable"
            }
        ]
    }

    return {
        "object": obj,
        "series": series,
        "summary": summarize_observations(series)
    }


def get_fields(embed):

    return {
        field.name: field.value
        for field in embed.fields
    }


@pytest.mark.parametrize(
    "value, unit, expected",
    [
        (None, "messages", "Unavailable"),
        (50, "messages", "50.00"),
        (0.95, "ratio", "95.00%"),
        (0, "ratio", "0.00%"),
        (1234, "messages", "1,234.00")
    ]
)
def test_format_measurement(
    value,
    unit,
    expected
):

    assert format_measurement(
        value,
        unit
    ) == expected


def test_observation_capabilities(obj):

    embed = build_observation_types_embed({
        "object": obj,
        "observation_types": [
            "message_count",
            "collection_coverage"
        ],
        "supported_periods": ["24h", "7d", "30d"],
        "interval": "1h"
    })

    fields = get_fields(embed)

    assert "Message Count" in (
        fields["Available Observations"]
    )

    assert "Collection Coverage" in (
        fields["Available Observations"]
    )


def test_no_capabilities(obj):

    embed = build_observation_types_embed({
        "object": obj,
        "observation_types": [],
        "supported_periods": [],
        "interval": None
    })

    fields = get_fields(embed)

    assert fields["Available Observations"] == (
        "No supported observations."
    )

    assert "Supported Periods" not in fields


def test_observation_title(result):

    embed = build_observations_embed(result)

    assert embed.title == "ARGUS | Message Count"


def test_observation_total(result):

    fields = get_fields(
        build_observations_embed(result)
    )

    assert fields["Reliable Message Total"] == (
        "50.00"
    )


def test_observation_mean(result):

    fields = get_fields(
        build_observations_embed(result)
    )

    assert fields["Mean"] == "50.00"


def test_observation_quality(result):

    fields = get_fields(
        build_observations_embed(result)
    )

    assert "Reliable: 1" in (
        fields["Collection Quality"]
    )


def test_observation_availability(result):

    fields = get_fields(
        build_observations_embed(result)
    )

    assert "Expected: 1" in (
        fields["Observation Availability"]
    )


def test_observation_peak(result):

    fields = get_fields(
        build_observations_embed(result)
    )

    assert fields["Peak Observation"] == (
        "<t:1767225600:F>"
    )


def test_no_reliable_data(result):

    result["series"]["observations"][0][
        "quality"
    ] = "partial"

    result["summary"] = summarize_observations(
        result["series"]
    )

    fields = get_fields(
        build_observations_embed(result)
    )

    assert fields["Statistical Summary"] == (
        "No reliable measurements available."
    )

    assert "Mean" not in fields


def test_coverage_presentation(result):

    result["series"]["observation_type"] = (
        "collection_coverage"
    )

    result["series"]["unit"] = "ratio"

    result["series"]["observations"][0][
        "value"
    ] = 0.98

    result["summary"] = summarize_observations(
        result["series"]
    )

    fields = get_fields(
        build_observations_embed(result)
    )

    assert fields["Mean"] == "98.00%"

    assert "Reliable Message Total" not in fields
