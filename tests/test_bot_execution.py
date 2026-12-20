from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import httpx
import pytest

import bot


@pytest.fixture
def interaction():

    return SimpleNamespace(
        guild_id=999999,
        guild=SimpleNamespace(id=999999),
        user=SimpleNamespace(id=123456),
        permissions=SimpleNamespace(
            manage_guild=True
        ),
        response=SimpleNamespace(
            send_message=AsyncMock(),
            defer=AsyncMock()
        ),
        followup=SimpleNamespace(
            send=AsyncMock()
        )
    )


@pytest.fixture
def operations(monkeypatch):

    service = AsyncMock()

    monkeypatch.setattr(
        bot,
        "ontology_operations",
        service
    )

    return service


@pytest.fixture
def rendering(monkeypatch):

    service = AsyncMock()

    monkeypatch.setattr(
        bot,
        "rendering_service",
        service
    )

    return service


def make_http_error(status_code):

    request = httpx.Request(
        "GET",
        "http://localhost/ontology"
    )

    response = httpx.Response(
        status_code,
        request=request
    )

    return httpx.HTTPStatusError(
        "Synthetic HTTP error",
        request=request,
        response=response
    )


async def execute_command(
    command_name,
    interaction,
    **arguments
):

    command = bot.tree.get_command(
        command_name
    )

    assert command is not None

    await command.callback(
        interaction,
        **arguments
    )


def assert_ephemeral_response(interaction):

    interaction.followup.send.assert_awaited_once()

    assert (
        interaction.followup.send
        .call_args.kwargs["ephemeral"]
        is True
    )

COMMAND_CASES = [
    (
        "ontology",
        "get_overview",
        "build_overview_embed",
        {},
        (),
        {}
    ),
    (
        "object_search",
        "search_objects",
        "build_search_embed",
        {"query": "synthetic"},
        (),
        {
            "query": "synthetic",
            "object_type": None,
            "page": 1
        }
    ),
    (
        "object",
        "inspect_object",
        "build_object_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {}
    ),
    (
        "object_children",
        "get_children",
        "build_graph_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {"page": 1}
    ),
    (
        "object_parent",
        "get_parent",
        "build_parent_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {}
    ),
    (
        "object_descendants",
        "get_descendants",
        "build_graph_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {"page": 1}
    ),
    (
        "object_observation_types",
        "get_observation_types",
        "build_observation_types_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {}
    ),
    (
        "object_observations",
        "get_observations",
        "build_observations_embed",
        {"object_id": "synthetic-object"},
        ("synthetic-object",),
        {
            "observation_type": "message_count",
            "period": "7d"
        }
    )
]


@pytest.mark.parametrize(
    (
        "command_name, method_name, builder_name, "
        "arguments, expected_args, expected_kwargs"
    ),
    COMMAND_CASES
)
async def test_successful_command_execution(
    command_name,
    method_name,
    builder_name,
    arguments,
    expected_args,
    expected_kwargs,
    interaction,
    operations,
    monkeypatch
):

    result = {
        "synthetic": True
    }

    operation = getattr(
        operations,
        method_name
    )

    operation.return_value = result

    embed = discord.Embed(
        title="Synthetic result"
    )

    builder = Mock(
        return_value=embed
    )

    monkeypatch.setattr(
        bot,
        builder_name,
        builder
    )

    await execute_command(
        command_name,
        interaction,
        **arguments
    )

    operation.assert_awaited_once_with(
        *expected_args,
        **expected_kwargs
    )

    if command_name == "object_children":

        builder.assert_called_once_with(
            result,
            "children"
        )

    elif command_name == "object_descendants":

        builder.assert_called_once_with(
            result,
            "descendants"
        )

    else:

        builder.assert_called_once_with(
            result
        )

    interaction.response.defer.assert_awaited_once_with(
        ephemeral=True
    )

    assert_ephemeral_response(interaction)

    response = (
        interaction.followup.send
        .call_args.kwargs
    )

    assert response["embed"] is embed

    interaction.response.send_message.assert_not_called()

@pytest.mark.parametrize(
    (
        "command_name, method_name, builder_name, "
        "arguments, expected_args, expected_kwargs"
    ),
    COMMAND_CASES
)
@pytest.mark.parametrize(
    "status_code",
    [404, 422, 500, 503]
)
async def test_command_http_failure(
    command_name,
    method_name,
    builder_name,
    arguments,
    expected_args,
    expected_kwargs,
    status_code,
    interaction,
    operations,
    monkeypatch
):

    operation = getattr(
        operations,
        method_name
    )

    operation.side_effect = make_http_error(
        status_code
    )

    builder = Mock()

    monkeypatch.setattr(
        bot,
        builder_name,
        builder
    )

    await execute_command(
        command_name,
        interaction,
        **arguments
    )

    operation.assert_awaited_once()

    builder.assert_not_called()

    assert_ephemeral_response(interaction)

    response = interaction.followup.send.call_args

    assert len(response.args) >= 1

    assert isinstance(
        response.args[0],
        str
    )

    assert "embed" not in response.kwargs

@pytest.mark.parametrize(
    (
        "command_name, method_name, builder_name, "
        "arguments, expected_args, expected_kwargs"
    ),
    COMMAND_CASES
)
async def test_command_connection_failure(
    command_name,
    method_name,
    builder_name,
    arguments,
    expected_args,
    expected_kwargs,
    interaction,
    operations,
    monkeypatch
):

    operation = getattr(
        operations,
        method_name
    )

    operation.side_effect = httpx.ConnectError(
        "Synthetic connection failure"
    )

    builder = Mock()

    monkeypatch.setattr(
        bot,
        builder_name,
        builder
    )

    await execute_command(
        command_name,
        interaction,
        **arguments
    )

    operation.assert_awaited_once()

    builder.assert_not_called()

    assert_ephemeral_response(interaction)

VISUALIZATION_CASES = [
    (
        "object_chart",
        "get_observations",
        "generate_observation_chart",
        "build_observations_embed",
        "observation.png"
    ),
    (
        "object_graph",
        "get_children",
        "generate_hierarchy_chart",
        "build_graph_embed",
        "hierarchy.png"
    )
]


@pytest.mark.parametrize(
    (
        "command_name, method_name, renderer_name, "
        "builder_name, filename"
    ),
    VISUALIZATION_CASES
)
async def test_successful_visualization(
    command_name,
    method_name,
    renderer_name,
    builder_name,
    filename,
    interaction,
    operations,
    rendering,
    monkeypatch
):

    result = {
        "synthetic": True
    }

    operation = getattr(
        operations,
        method_name
    )

    operation.return_value = result

    buffer = BytesIO(
        b"synthetic-image"
    )

    rendering.render.return_value = buffer

    embed = discord.Embed(
        title="Synthetic visualization"
    )

    builder = Mock(
        return_value=embed
    )

    monkeypatch.setattr(
        bot,
        builder_name,
        builder
    )

    await execute_command(
        command_name,
        interaction,
        object_id="synthetic-object"
    )

    operation.assert_awaited_once()

    rendering.render.assert_awaited_once_with(
        getattr(bot, renderer_name),
        result
    )

    assert_ephemeral_response(interaction)

    response = (
        interaction.followup.send
        .call_args.kwargs
    )

    assert response["embed"] is embed

    assert response["file"].filename == filename

    assert embed.image.url == (
        f"attachment://{filename}"
    )

    assert buffer.closed

@pytest.mark.parametrize(
    (
        "command_name, method_name, renderer_name, "
        "builder_name, filename"
    ),
    VISUALIZATION_CASES
)
@pytest.mark.parametrize(
    "error_type, expected_message",
    [
        (
            bot.RenderingBusyError,
            "busy"
        ),
        (
            bot.RenderingTimeoutError,
            "time limit"
        )
    ]
)
async def test_visualization_rendering_failure(
    command_name,
    method_name,
    renderer_name,
    builder_name,
    filename,
    error_type,
    expected_message,
    interaction,
    operations,
    rendering,
    monkeypatch
):

    operation = getattr(
        operations,
        method_name
    )

    operation.return_value = {
        "synthetic": True
    }

    rendering.render.side_effect = error_type(
        "Synthetic rendering failure"
    )

    builder = Mock()

    monkeypatch.setattr(
        bot,
        builder_name,
        builder
    )

    await execute_command(
        command_name,
        interaction,
        object_id="synthetic-object"
    )

    rendering.render.assert_awaited_once()

    builder.assert_not_called()

    assert_ephemeral_response(interaction)

    message = (
        interaction.followup.send
        .call_args.args[0]
    )

    assert expected_message in message.lower()

@pytest.mark.parametrize(
    (
        "command_name, method_name, renderer_name, "
        "builder_name, filename"
    ),
    VISUALIZATION_CASES
)
@pytest.mark.parametrize(
    "status_code",
    [404, 422, 500, 503]
)
async def test_visualization_api_failure(
    command_name,
    method_name,
    renderer_name,
    builder_name,
    filename,
    status_code,
    interaction,
    operations,
    rendering
):

    operation = getattr(
        operations,
        method_name
    )

    operation.side_effect = make_http_error(
        status_code
    )

    await execute_command(
        command_name,
        interaction,
        object_id="synthetic-object"
    )

    operation.assert_awaited_once()

    rendering.render.assert_not_called()

    assert_ephemeral_response(interaction)

@pytest.mark.parametrize(
    (
        "command_name, method_name, renderer_name, "
        "builder_name, filename"
    ),
    VISUALIZATION_CASES
)
async def test_visualization_delivery_failure_cleanup(
    command_name,
    method_name,
    renderer_name,
    builder_name,
    filename,
    interaction,
    operations,
    rendering,
    monkeypatch
):

    operation = getattr(
        operations,
        method_name
    )

    operation.return_value = {
        "synthetic": True
    }

    buffer = BytesIO(
        b"synthetic-image"
    )

    rendering.render.return_value = buffer

    monkeypatch.setattr(
        bot,
        builder_name,
        Mock(
            return_value=discord.Embed(
                title="Synthetic chart"
            )
        )
    )

    interaction.followup.send.side_effect = (
        RuntimeError(
            "Synthetic delivery failure"
        )
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic delivery failure"
    ):

        await execute_command(
            command_name,
            interaction,
            object_id="synthetic-object"
        )

    assert buffer.closed

async def test_authorized_autocomplete(
    interaction,
    operations
):

    operations.autocomplete_objects.return_value = [
        {
            "object_id": "synthetic-object",
            "object_type": "server",
            "name": "Synthetic Server",
            "external_id": "111111"
        }
    ]

    choices = await bot.ontology_object_autocomplete(
        interaction,
        "Synthetic"
    )

    operations.autocomplete_objects.assert_awaited_once_with(
        "Synthetic"
    )

    assert len(choices) == 1

    assert choices[0].value == "synthetic-object"

    assert "Synthetic Server" in choices[0].name


async def test_autocomplete_connection_failure(
    interaction,
    operations
):

    operations.autocomplete_objects.side_effect = (
        httpx.ConnectError(
            "Synthetic connection failure"
        )
    )

    choices = await bot.ontology_object_autocomplete(
        interaction,
        "Synthetic"
    )

    assert choices == []


async def test_autocomplete_invalid_query(
    interaction,
    operations
):

    operations.autocomplete_objects.side_effect = (
        ValueError(
            "Synthetic invalid query"
        )
    )

    choices = await bot.ontology_object_autocomplete(
        interaction,
        "Synthetic"
    )

    assert choices == []

