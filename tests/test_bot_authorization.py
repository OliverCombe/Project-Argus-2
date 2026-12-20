from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import bot


CONTROL_GUILD = 999999
OPERATOR = 123456
UNAUTHORIZED_USER = 999888
OTHER_GUILD = 111111


def make_interaction(
    guild_id=CONTROL_GUILD,
    user_id=OPERATOR
):

    return SimpleNamespace(
        guild_id=guild_id,
        guild=(
            SimpleNamespace(id=guild_id)
            if guild_id is not None
            else None
        ),
        user=SimpleNamespace(
            id=user_id
        ),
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
def protected_services(monkeypatch):

    services = SimpleNamespace(
        ontology=AsyncMock(),
        rendering=AsyncMock(),
        api_get=AsyncMock(),
        api_post=AsyncMock()
    )

    monkeypatch.setattr(
        bot,
        "ontology_operations",
        services.ontology
    )

    monkeypatch.setattr(
        bot,
        "rendering_service",
        services.rendering
    )

    monkeypatch.setattr(
        bot,
        "get",
        services.api_get
    )

    monkeypatch.setattr(
        bot,
        "post",
        services.api_post
    )

    return services

async def test_authorized_operator():

    interaction = make_interaction()

    result = await bot.require_operator(
        interaction
    )

    assert result is True

    interaction.response.send_message.assert_not_called()


@pytest.mark.parametrize(
    "guild_id, user_id",
    [
        (CONTROL_GUILD, UNAUTHORIZED_USER),
        (OTHER_GUILD, OPERATOR),
        (OTHER_GUILD, UNAUTHORIZED_USER),
        (None, OPERATOR),
        (None, UNAUTHORIZED_USER)
    ]
)
async def test_unauthorized_operator(
    guild_id,
    user_id
):

    interaction = make_interaction(
        guild_id=guild_id,
        user_id=user_id
    )

    result = await bot.require_operator(
        interaction
    )

    assert result is False

    interaction.response.send_message.assert_awaited_once()

    assert (
        interaction.response.send_message
        .call_args.kwargs["ephemeral"]
        is True
    )

    interaction.response.defer.assert_not_called()

PROTECTED_COMMANDS = [
    ("ontology", {}),
    ("ontology_health", {}),
    (
        "object_search",
        {"query": "synthetic"}
    ),
    (
        "object",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_children",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_parent",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_descendants",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_observation_types",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_observations",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_chart",
        {"object_id": "synthetic-object"}
    ),
    (
        "object_graph",
        {"object_id": "synthetic-object"}
    )
]


UNAUTHORIZED_CONTEXTS = [
    (CONTROL_GUILD, UNAUTHORIZED_USER),
    (OTHER_GUILD, OPERATOR),
    (OTHER_GUILD, UNAUTHORIZED_USER),
    (None, OPERATOR),
    (None, UNAUTHORIZED_USER)
]


@pytest.mark.parametrize(
    "command_name, arguments",
    PROTECTED_COMMANDS
)
@pytest.mark.parametrize(
    "guild_id, user_id",
    UNAUTHORIZED_CONTEXTS
)
async def test_protected_command_denial(
    command_name,
    arguments,
    guild_id,
    user_id,
    protected_services
):

    interaction = make_interaction(
        guild_id=guild_id,
        user_id=user_id
    )

    command = bot.tree.get_command(
        command_name
    )

    assert command is not None

    await command.callback(
        interaction,
        **arguments
    )

    interaction.response.send_message.assert_awaited_once()

    assert (
        interaction.response.send_message
        .call_args.kwargs["ephemeral"]
        is True
    )

    interaction.response.defer.assert_not_called()

    interaction.followup.send.assert_not_called()

    assert protected_services.ontology.mock_calls == []

    assert protected_services.rendering.mock_calls == []

    protected_services.api_get.assert_not_called()

    protected_services.api_post.assert_not_called()

@pytest.mark.parametrize(
    "guild_id, user_id",
    UNAUTHORIZED_CONTEXTS
)
@pytest.mark.parametrize(
    "current",
    [
        "",
        "Discord",
        "111111"
    ]
)
async def test_unauthorized_autocomplete(
    guild_id,
    user_id,
    current,
    protected_services
):

    interaction = make_interaction(
        guild_id=guild_id,
        user_id=user_id
    )

    choices = await bot.ontology_object_autocomplete(
        interaction,
        current
    )

    assert choices == []

    assert protected_services.ontology.mock_calls == []

    protected_services.api_get.assert_not_called()

    interaction.response.send_message.assert_not_called()

    interaction.followup.send.assert_not_called()

@pytest.mark.parametrize(
    "handler_name",
    [
        "execute_graph_command",
        "execute_observation_command"
    ]
)
@pytest.mark.parametrize(
    "guild_id, user_id",
    UNAUTHORIZED_CONTEXTS
)
async def test_handler_authorization_precedes_execution(
    handler_name,
    guild_id,
    user_id
):

    interaction = make_interaction(
        guild_id=guild_id,
        user_id=user_id
    )

    operation = AsyncMock()

    def forbidden_embed_builder(result):

        pytest.fail(
            "Unauthorized embed construction."
        )

    handler = getattr(
        bot,
        handler_name
    )

    await handler(
        interaction,
        operation,
        forbidden_embed_builder
    )

    operation.assert_not_called()

    interaction.response.defer.assert_not_called()

    interaction.followup.send.assert_not_called()

    interaction.response.send_message.assert_awaited_once()
