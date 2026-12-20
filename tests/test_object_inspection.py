from unittest.mock import AsyncMock

import pytest

from ontology.operations import OntologyOperations


@pytest.fixture
def mock_client():

    client = AsyncMock()

    client.get_object.return_value = {
        "object_id": "synthetic-object",
        "name": "Test Server",
        "object_type": "server",
        "platform": "discord",
        "external_id": "111111"
    }

    client.get_observation_types.return_value = {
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

    client.search.return_value = {
        "objects": [
            client.get_object.return_value
        ]
    }

    client.list_objects.return_value = {
        "objects": [
            client.get_object.return_value
        ]
    }

    return client


@pytest.fixture
def operations(mock_client):

    return OntologyOperations(
        client=mock_client
    )


async def test_inspect_object(
    operations,
    mock_client
):

    result = await operations.inspect_object(
        "synthetic-object"
    )

    assert result["object"] == (
        mock_client.get_object.return_value
    )

    mock_client.get_object.assert_awaited_once_with(
        "synthetic-object"
    )


async def test_inspect_observation_types(
    operations
):

    result = await operations.inspect_object(
        "synthetic-object"
    )

    assert result["observation_types"] == [
        "message_count",
        "collection_coverage"
    ]


async def test_inspect_supported_periods(
    operations
):

    result = await operations.inspect_object(
        "synthetic-object"
    )

    assert result["supported_periods"] == [
        "24h",
        "7d",
        "30d"
    ]


async def test_inspect_interval(operations):

    result = await operations.inspect_object(
        "synthetic-object"
    )

    assert result["interval"] == "1h"


async def test_inspect_backend_failure(
    operations,
    mock_client
):

    mock_client.get_object.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await operations.inspect_object(
            "synthetic-object"
        )

    mock_client.get_observation_types.assert_not_called()


async def test_autocomplete_search(
    operations,
    mock_client
):

    result = await operations.autocomplete_objects(
        "Server"
    )

    mock_client.search.assert_awaited_once_with(
        query="Server",
        limit=25
    )

    assert len(result) == 1


@pytest.mark.parametrize(
    "query",
    ["", "   "]
)
async def test_autocomplete_empty(
    operations,
    mock_client,
    query
):

    await operations.autocomplete_objects(query)

    mock_client.list_objects.assert_awaited_once_with(
        limit=25
    )

    mock_client.search.assert_not_called()


async def test_autocomplete_whitespace(
    operations,
    mock_client
):

    await operations.autocomplete_objects(
        "  Server  "
    )

    mock_client.search.assert_awaited_once_with(
        query="Server",
        limit=25
    )


async def test_autocomplete_invalid_length(
    operations,
    mock_client
):

    result = await operations.autocomplete_objects(
        "x" * 201
    )

    assert result == []

    mock_client.search.assert_not_called()

    mock_client.list_objects.assert_not_called()


async def test_autocomplete_result_limit(
    operations,
    mock_client
):

    mock_client.search.return_value = {
        "objects": [
            {"object_id": str(i)}
            for i in range(50)
        ]
    }

    result = await operations.autocomplete_objects(
        "Server"
    )

    assert len(result) == 25


async def test_autocomplete_no_matches(
    operations,
    mock_client
):

    mock_client.search.return_value = {
        "objects": []
    }

    result = await operations.autocomplete_objects(
        "nonexistent"
    )

    assert result == []


async def test_autocomplete_backend_failure(
    operations,
    mock_client
):

    mock_client.search.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await operations.autocomplete_objects(
            "Server"
        )
