from unittest.mock import AsyncMock

import pytest

from ontology.operations import OntologyOperations


@pytest.fixture
def mock_client():

    client = AsyncMock()

    client.get_health.return_value = {
        "status": "operational"
    }

    counts = {
        "platform": 1,
        "server": 2,
        "channel": 15,
        "data_source": 1
    }

    async def list_objects(object_type, limit):

        return {
            "total_objects": counts[object_type],
            "objects": []
        }

    client.list_objects.side_effect = list_objects

    client.search.return_value = {
        "query": "Discord",
        "total_matches": 0,
        "objects": []
    }

    return client


@pytest.fixture
def operations(mock_client):

    return OntologyOperations(
        client=mock_client
    )


async def test_overview_total(operations):

    result = await operations.get_overview()

    assert result["total_objects"] == 19


async def test_overview_counts(operations):

    result = await operations.get_overview()

    assert result["counts"] == {
        "platform": 1,
        "server": 2,
        "channel": 15,
        "data_source": 1
    }


async def test_overview_status(operations):

    result = await operations.get_overview()

    assert result["status"] == "operational"


async def test_overview_efficient_requests(
    operations,
    mock_client
):

    await operations.get_overview()

    assert mock_client.list_objects.await_count == 4

    for call in mock_client.list_objects.await_args_list:

        assert call.kwargs["limit"] == 1


async def test_search_default(
    operations,
    mock_client
):

    await operations.search_objects("Discord")

    mock_client.search.assert_awaited_once_with(
        query="Discord",
        object_type=None,
        limit=10,
        offset=0
    )


async def test_search_second_page(
    operations,
    mock_client
):

    await operations.search_objects(
        "Discord",
        page=2
    )

    mock_client.search.assert_awaited_once_with(
        query="Discord",
        object_type=None,
        limit=10,
        offset=10
    )


async def test_search_object_type(
    operations,
    mock_client
):

    await operations.search_objects(
        "Discord",
        object_type="server"
    )

    mock_client.search.assert_awaited_once_with(
        query="Discord",
        object_type="server",
        limit=10,
        offset=0
    )


@pytest.mark.parametrize(
    "page",
    [0, -1]
)
async def test_invalid_page(
    operations,
    mock_client,
    page
):

    with pytest.raises(ValueError):

        await operations.search_objects(
            "Discord",
            page=page
        )

    mock_client.search.assert_not_called()


async def test_invalid_object_type(
    operations,
    mock_client
):

    with pytest.raises(ValueError):

        await operations.search_objects(
            "Discord",
            object_type="unsupported"
        )

    mock_client.search.assert_not_called()


async def test_overview_backend_failure(
    operations,
    mock_client
):

    mock_client.get_health.side_effect = RuntimeError(
        "Synthetic failure"
    )

    with pytest.raises(RuntimeError):

        await operations.get_overview()


async def test_search_backend_failure(
    operations,
    mock_client
):

    mock_client.search.side_effect = RuntimeError(
        "Synthetic failure"
    )

    with pytest.raises(RuntimeError):

        await operations.search_objects(
            "Discord"
        )
