import pytest

from ontology.presentation import (
    build_object_choices,
    build_object_embed,
    format_property_value,
)


@pytest.fixture
def inspection():

    return {
        "object": {
            "object_id": "synthetic-object",
            "external_id": "111111",
            "name": "Test Server",
            "object_type": "server",
            "platform": "discord",
            "created_at": "2026-01-01T00:00:00+00:00",
            "properties": {
                "collection_enabled": True,
                "reporting_enabled": False
            }
        },
        "observation_types": [
            "message_count",
            "collection_coverage"
        ],
        "supported_periods": [
            "24h",
            "7d",
            "30d"
        ],
        "interval": "1h"
    }


def get_fields(embed):

    return {
        field.name: field.value
        for field in embed.fields
    }


@pytest.mark.parametrize(
    "value, expected",
    [
        (True, "Yes"),
        (False, "No"),
        ("gateway", "gateway"),
        (123, "123")
    ]
)
def test_format_property_value(
    value,
    expected
):

    assert format_property_value(value) == expected


def test_object_title(inspection):

    embed = build_object_embed(inspection)

    assert embed.title == "ARGUS | Test Server"


def test_object_type(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Object Type"] == "Server"


def test_object_identifier(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Object ID"] == (
        "`synthetic-object`"
    )


def test_external_identifier(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["External ID"] == "`111111`"


def test_object_properties(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert "Collection Enabled:** Yes" in (
        fields["Properties"]
    )

    assert "Reporting Enabled:** No" in (
        fields["Properties"]
    )


def test_unknown_property_excluded(inspection):

    inspection["object"]["properties"][
        "internal_metadata"
    ] = "restricted-value"

    embed = build_object_embed(inspection)

    assert "restricted-value" not in str(
        embed.to_dict()
    )


def test_empty_properties(inspection):

    inspection["object"]["properties"] = {}

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Properties"] == (
        "No additional properties."
    )


def test_available_observations(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert "Message Count" in (
        fields["Available Observations"]
    )

    assert "Collection Coverage" in (
        fields["Available Observations"]
    )


def test_no_observations(inspection):

    inspection["observation_types"] = []

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Available Observations"] == (
        "No supported observations."
    )

    assert "Supported Periods" not in fields


def test_supported_periods(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Supported Periods"] == (
        "24h, 7d, 30d"
    )


def test_registration_timestamp(inspection):

    fields = get_fields(
        build_object_embed(inspection)
    )

    assert fields["Registered"] == (
        "<t:1767225600:F>"
    )


def test_autocomplete_choice(inspection):

    choices = build_object_choices([
        inspection["object"]
    ])

    assert len(choices) == 1

    assert choices[0].name == (
        "Server | Test Server | 111111"
    )

    assert choices[0].value == (
        "synthetic-object"
    )


def test_autocomplete_choice_limit(inspection):

    choices = build_object_choices([
        inspection["object"].copy()
        for _ in range(50)
    ])

    assert len(choices) == 25


def test_autocomplete_label_length(inspection):

    inspection["object"]["name"] = "x" * 200

    choices = build_object_choices([
        inspection["object"]
    ])

    assert len(choices[0].name) <= 100


def test_autocomplete_empty_choices():

    assert build_object_choices([]) == []
