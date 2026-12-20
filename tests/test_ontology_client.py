from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest

from ontology.client import OntologyClient


@pytest.fixture
def client():

    return OntologyClient()


@pytest.fixture
def mock_get(monkeypatch):

    mock = AsyncMock(
        return_value={"status": "ok"}
    )

    monkeypatch.setattr(
        "ontology.client.get",
        mock
    )

    return mock


def get_request(mock_get):

    endpoint = mock_get.call_args.args[0]

    parsed = urlsplit(endpoint)

    return (
        parsed.path,
        parse_qs(parsed.query)
    )

async def test_list_objects(client, mock_get):

    result = await client.list_objects()

    assert result == {"status": "ok"}

    path, params = get_request(mock_get)

    assert path == "/ontology/objects"

    assert params == {
        "limit": ["50"],
        "offset": ["0"]
    }


async def test_list_objects_filters(
    client,
    mock_get
):

    await client.list_objects(
        object_type="server",
        platform="discord"
    )

    path, params = get_request(mock_get)

    assert path == "/ontology/objects"

    assert params["object_type"] == ["server"]

    assert params["platform"] == ["discord"]


async def test_list_objects_pagination(
    client,
    mock_get
):

    await client.list_objects(
        limit=25,
        offset=50
    )

    _, params = get_request(mock_get)

    assert params["limit"] == ["25"]

    assert params["offset"] == ["50"]


async def test_get_object(client, mock_get):

    await client.get_object("object-123")

    mock_get.assert_awaited_once_with(
        "/ontology/objects/object-123"
    )


async def test_search(client, mock_get):

    await client.search("Discord")

    path, params = get_request(mock_get)

    assert path == "/ontology/search"

    assert params["q"] == ["Discord"]


async def test_search_url_encoding(
    client,
    mock_get
):

    await client.search(
        "Research & Development"
    )

    _, params = get_request(mock_get)

    assert params["q"] == [
        "Research & Development"
    ]


async def test_search_filters(
    client,
    mock_get
):

    await client.search(
        "Discord",
        object_type="server",
        platform="discord",
        limit=10,
        offset=20
    )

    _, params = get_request(mock_get)

    assert params == {
        "q": ["Discord"],
        "object_type": ["server"],
        "platform": ["discord"],
        "limit": ["10"],
        "offset": ["20"]
    }


async def test_search_whitespace(
    client,
    mock_get
):

    await client.search("  Discord  ")

    _, params = get_request(mock_get)

    assert params["q"] == ["Discord"]

async def test_get_children(
    client,
    mock_get
):

    await client.get_children(
        "server-123",
        limit=10,
        offset=20
    )

    path, params = get_request(mock_get)

    assert path == (
        "/ontology/objects/"
        "server-123/children"
    )

    assert params == {
        "limit": ["10"],
        "offset": ["20"]
    }


async def test_get_parent(
    client,
    mock_get
):

    await client.get_parent("channel-123")

    mock_get.assert_awaited_once_with(
        "/ontology/objects/"
        "channel-123/parent"
    )


async def test_get_descendants(
    client,
    mock_get
):

    await client.get_descendants(
        "platform-123",
        limit=100,
        offset=200
    )

    path, params = get_request(mock_get)

    assert path == (
        "/ontology/objects/"
        "platform-123/descendants"
    )

    assert params == {
        "limit": ["100"],
        "offset": ["200"]
    }


async def test_get_relationships(
    client,
    mock_get
):

    await client.get_relationships(
        "server-123"
    )

    mock_get.assert_awaited_once_with(
        "/ontology/objects/"
        "server-123/relationships"
    )

@pytest.mark.parametrize(
    "limit, offset",
    [
        (0, 0),
        (-1, 0),
        (201, 0),
        (50, -1)
    ]
)
async def test_invalid_pagination(
    client,
    mock_get,
    limit,
    offset
):

    with pytest.raises(ValueError):

        await client.list_objects(
            limit=limit,
            offset=offset
        )

    mock_get.assert_not_called()


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "x" * 201
    ]
)
async def test_invalid_search(
    client,
    mock_get,
    query
):

    with pytest.raises(ValueError):

        await client.search(query)

    mock_get.assert_not_called()


@pytest.mark.parametrize(
    "object_id",
    [
        "",
        "   ",
        ".",
        ".."
    ]
)
async def test_invalid_object_id(
    client,
    mock_get,
    object_id
):

    with pytest.raises(ValueError):

        await client.get_object(object_id)

    mock_get.assert_not_called()


async def test_invalid_observation_period(
    client,
    mock_get
):

    with pytest.raises(ValueError):

        await client.get_observations(
            "server-123",
            period="365d"
        )

    mock_get.assert_not_called()


async def test_invalid_observation_type(
    client,
    mock_get
):

    with pytest.raises(ValueError):

        await client.get_observations(
            "server-123",
            observation_type="unsupported"
        )

    mock_get.assert_not_called()


async def test_object_id_url_encoding(
    client,
    mock_get
):

    await client.get_object(
        "object?test#fragment"
    )

    mock_get.assert_awaited_once_with(
        "/ontology/objects/"
        "object%3Ftest%23fragment"
    )

async def test_backend_error_propagation(
    client,
    mock_get
):

    mock_get.side_effect = RuntimeError(
        "Synthetic backend failure"
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic backend failure"
    ):

        await client.list_objects()

async def test_get_observation_types(
    client,
    mock_get
):

    await client.get_observation_types(
        "server-123"
    )

    mock_get.assert_awaited_once_with(
        "/ontology/objects/"
        "server-123/observation-types"
    )


async def test_get_observations_default(
    client,
    mock_get
):

    await client.get_observations(
        "server-123"
    )

    path, params = get_request(mock_get)

    assert path == (
        "/ontology/objects/"
        "server-123/observations"
    )

    assert params == {
        "observation_type": ["message_count"],
        "period": ["7d"]
    }


async def test_get_coverage_observations(
    client,
    mock_get
):

    await client.get_observations(
        "server-123",
        observation_type="collection_coverage",
        period="30d"
    )

    _, params = get_request(mock_get)

    assert params == {
        "observation_type": [
            "collection_coverage"
        ],
        "period": ["30d"]
    }


async def test_get_health(
    client,
    mock_get
):

    await client.get_health()

    mock_get.assert_awaited_once_with(
        "/system/ontology"
    )
