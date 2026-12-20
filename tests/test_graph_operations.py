from unittest.mock import AsyncMock

import pytest

from ontology.operations import OntologyOperations


@pytest.fixture
def mock_client():

    client = AsyncMock()

    client.get_object.return_value = {
        "object_id": "source",
        "name": "Test Server",
        "object_type": "server",
        "platform": "discord",
        "external_id": "111111"
    }

    client.get_children.return_value = {
        "object_id": "source",
        "total_children": 0,
        "returned_children": 0,
        "children": [],
        "limit": 10,
        "offset": 0,
        "has_more": False
    }

    client.get_parent.return_value = {
        "object_id": "source",
        "parent": None
    }

    client.get_descendants.return_value = {
        "object_id": "source",
        "total_descendants": 0,
        "returned_descendants": 0,
        "descendants": [],
        "limit": 10,
        "offset": 0,
        "has_more": False
    }

    return client


@pytest.fixture
def operations(mock_client):

    return OntologyOperations(
        client=mock_client
    )


@pytest.mark.parametrize(
    "page, expected",
    [
        (1, 0),
        (2, 10),
        (3, 20),
        (10000, 99990)
    ]
)
def test_graph_offset(
    operations,
    page,
    expected
):

    assert operations.graph_offset(page) == expected


@pytest.mark.parametrize(
    "page",
    [0, -1, 10001]
)
def test_invalid_graph_offset(
    operations,
    page
):

    with pytest.raises(ValueError):

        operations.graph_offset(page)


async def test_get_children(
    operations,
    mock_client
):

    result = await operations.get_children(
        "source"
    )

    assert result["object"] == (
        mock_client.get_object.return_value
    )

    mock_client.get_children.assert_awaited_once_with(
        "source",
        limit=10,
        offset=0
    )


async def test_children_pagination(
    operations,
    mock_client
):

    await operations.get_children(
        "source",
        page=3
    )

    mock_client.get_children.assert_awaited_once_with(
        "source",
        limit=10,
        offset=20
    )


async def test_get_parent(
    operations,
    mock_client
):

    result = await operations.get_parent(
        "source"
    )

    assert result["parent"] is None

    mock_client.get_parent.assert_awaited_once_with(
        "source"
    )


async def test_get_descendants(
    operations,
    mock_client
):

    result = await operations.get_descendants(
        "source"
    )

    assert result["total_descendants"] == 0

    mock_client.get_descendants.assert_awaited_once_with(
        "source",
        limit=10,
        offset=0
    )


async def test_descendants_pagination(
    operations,
    mock_client
):

    await operations.get_descendants(
        "source",
        page=2
    )

    mock_client.get_descendants.assert_awaited_once_with(
        "source",
        limit=10,
        offset=10
    )


@pytest.mark.parametrize(
    "method",
    [
        "get_children",
        "get_parent",
        "get_descendants"
    ]
)
async def test_source_failure(
    operations,
    mock_client,
    method
):

    mock_client.get_object.side_effect = (
        RuntimeError("Synthetic failure")
    )

    with pytest.raises(RuntimeError):

        await getattr(operations, method)(
            "source"
        )

    getattr(
        mock_client,
        method
    ).assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "get_children",
        "get_descendants"
    ]
)
async def test_invalid_page_no_requests(
    operations,
    mock_client,
    method
):

    with pytest.raises(ValueError):

        await getattr(operations, method)(
            "source",
            page=0
        )

    mock_client.get_object.assert_not_called()

    getattr(
        mock_client,
        method
    ).assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "get_children",
        "get_parent",
        "get_descendants"
    ]
)
async def test_graph_backend_failure(
    operations,
    mock_client,
    method
):

    getattr(
        mock_client,
        method
    ).side_effect = RuntimeError(
        "Synthetic failure"
    )

    with pytest.raises(RuntimeError):

        await getattr(operations, method)(
            "source"
        )
