import pytest

from ontology.presentation import (
    build_overview_embed,
    build_search_embed,
    format_object_type,
)


@pytest.fixture
def summary():

    return {
        "total_objects": 19,
        "counts": {
            "platform": 1,
            "server": 2,
            "channel": 15,
            "data_source": 1
        },
        "status": "operational"
    }


@pytest.fixture
def search_result():

    return {
        "query": "Discord",
        "total_matches": 1,
        "returned_matches": 1,
        "offset": 0,
        "limit": 10,
        "has_more": False,
        "objects": [
            {
                "object_id": "synthetic-object",
                "external_id": "111111",
                "name": "Discord Server",
                "object_type": "server",
                "platform": "discord"
            }
        ]
    }


@pytest.mark.parametrize(
    "object_type, expected",
    [
        ("platform", "Platform"),
        ("server", "Server"),
        ("channel", "Channel"),
        ("data_source", "Data Source"),
        ("unsupported", "Unknown")
    ]
)
def test_format_object_type(
    object_type,
    expected
):

    assert format_object_type(object_type) == expected


def test_overview_title(summary):

    embed = build_overview_embed(summary)

    assert embed.title == (
        "ARGUS | Ontology Overview"
    )


def test_overview_total(summary):

    embed = build_overview_embed(summary)

    fields = {
        field.name: field.value
        for field in embed.fields
    }

    assert fields["Total Objects"] == "19"


def test_overview_status(summary):

    embed = build_overview_embed(summary)

    fields = {
        field.name: field.value
        for field in embed.fields
    }

    assert fields["Synchronization Status"] == (
        "Operational"
    )


def test_search_title(search_result):

    embed = build_search_embed(search_result)

    assert embed.title == "ARGUS | Object Search"


def test_search_object_name(search_result):

    embed = build_search_embed(search_result)

    assert embed.fields[0].name == "Discord Server"


def test_search_object_id(search_result):

    embed = build_search_embed(search_result)

    assert "synthetic-object" in (
        embed.fields[0].value
    )


def test_search_external_id(search_result):

    embed = build_search_embed(search_result)

    assert "111111" in embed.fields[0].value


def test_empty_search(search_result):

    search_result["objects"] = []

    search_result["total_matches"] = 0

    embed = build_search_embed(search_result)

    assert embed.fields[0].value == (
        "No matching objects found."
    )


def test_search_result_limit(search_result):

    obj = search_result["objects"][0]

    search_result["objects"] = [
        obj.copy()
        for _ in range(20)
    ]

    search_result["total_matches"] = 20

    embed = build_search_embed(search_result)

    assert len(embed.fields) == 10


def test_search_pagination_footer(search_result):

    search_result["offset"] = 10

    search_result["total_matches"] = 15

    embed = build_search_embed(search_result)

    assert embed.footer.text == (
        "Showing 11–11 of 15 matches"
    )
