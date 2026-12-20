from unittest.mock import AsyncMock

import pytest

from ontology.operations import OntologyOperations


@pytest.fixture
def mock_client():

    client = AsyncMock()

    client.get_object.return_value = {
        "object_id": "server",
        "name": "Synthetic Server",
        "object_type": "server",
        "platform": "discord"
    }

    client.get_observation_types.return_value = {
        "object_id": "server",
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

    client.get_observations.return_value = {
        "object_id": "server",
        "observation_type": "message_count",
        "unit": "messages",
        "period": "7d",
        "interval": "1h",
        "observations": [
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "value": 50,
                "quality": "reliable"
            }
        ]
    }

    return client


@pytest.fixture
def operations(mock_client):

    return OntologyOperations(
        client=mock_client
    )


async def test_observation_types(
    operations,
    mock_client
):

    result = await operations.get_observation_types(
        "server"
    )

    assert result["object"] == (
        mock_client.get_object.return_value
    )

    assert "message_count" in (
        result["observation_types"]
    )


async def test_observation_retrieval(
    operations,
    mock_client
):

    await operations.get_observations(
        "server"
    )

    mock_client.get_observations.assert_awaited_once_with(
        "server",
        observation_type="message_count",
        period="7d"
    )


async def test_observation_summary(operations):

    result = await operations.get_observations(
        "server"
    )

    assert result["summary"]["total"] == 50

    assert result["summary"]["mean"] == 50


async def test_custom_period(
    operations,
    mock_client
):

    await operations.get_observations(
        "server",
        period="30d"
    )

    mock_client.get_observations.assert_awaited_once_with(
        "server",
        observation_type="message_count",
        period="30d"
    )


async def test_invalid_observation_type(
    operations,
    mock_client
):

    with pytest.raises(ValueError):

        await operations.get_observations(
            "server",
            observation_type="unsupported"
        )

    mock_client.get_object.assert_not_called()


async def test_invalid_period(
    operations,
    mock_client
):

    with pytest.raises(ValueError):

        await operations.get_observations(
            "server",
            period="365d"
        )

    mock_client.get_object.assert_not_called()


async def test_unsupported_object_observation(
    operations,
    mock_client
):

    mock_client.get_observation_types.return_value[
        "observation_types"
    ] = []

    with pytest.raises(ValueError):

        await operations.get_observations(
            "server"
        )

    mock_client.get_observations.assert_not_called()


async def test_unsupported_object_period(
    operations,
    mock_client
):

    mock_client.get_observation_types.return_value[
        "supported_periods"
    ] = ["24h"]

    with pytest.raises(ValueError):

        await operations.get_observations(
            "server",
            period="7d"
        )

    mock_client.get_observations.assert_not_called()


async def test_object_retrieval_failure(
    operations,
    mock_client
):

    mock_client.get_object.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await operations.get_observations(
            "server"
        )

    mock_client.get_observation_types.assert_not_called()

    mock_client.get_observations.assert_not_called()


async def test_capability_failure(
    operations,
    mock_client
):

    mock_client.get_observation_types.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await operations.get_observations(
            "server"
        )

    mock_client.get_observations.assert_not_called()


async def test_observation_backend_failure(
    operations,
    mock_client
):

    mock_client.get_observations.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await operations.get_observations(
            "server"
        )
