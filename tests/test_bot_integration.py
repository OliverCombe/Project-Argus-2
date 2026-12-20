from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

import bot


@pytest.fixture
def operator_interaction():

    return SimpleNamespace(
        guild_id=999999,
        guild=SimpleNamespace(
            id=999999
        ),
        user=SimpleNamespace(
            id=123456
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
def unauthorized_interaction(
    operator_interaction
):

    operator_interaction.user.id = 999888

    return operator_interaction


@pytest.fixture
def mock_ontology_operations(
    monkeypatch
):

    operations = AsyncMock()

    monkeypatch.setattr(
        bot,
        "ontology_operations",
        operations
    )

    return operations


@pytest.fixture
def mock_rendering_service(
    monkeypatch
):

    service = AsyncMock()

    monkeypatch.setattr(
        bot,
        "rendering_service",
        service
    )

    return service


@pytest.fixture
def mock_activity_buffer(
    monkeypatch
):

    buffer = Mock()

    buffer.flush = AsyncMock()

    monkeypatch.setattr(
        bot,
        "activity_buffer",
        buffer
    )

    return buffer

def test_bot_client_exists():

    assert isinstance(
        bot.client,
        discord.Client
    )


def test_command_tree_exists():

    assert isinstance(
        bot.tree,
        discord.app_commands.CommandTree
    )


def test_activity_buffer_not_initialized():

    assert bot.activity_buffer is None


def test_bot_not_connected():

    assert not bot.client.is_ready()


def test_rendering_service_exists():

    assert bot.rendering_service is not None


def test_ontology_operations_exists():

    assert bot.ontology_operations is not None


def test_main_entry_point_exists():

    assert callable(bot.main)


def test_main_initializes_activity_buffer(
    monkeypatch
):

    buffer = Mock()

    factory = Mock(
        return_value=buffer
    )

    monkeypatch.setattr(
        bot,
        "ActivityBuffer",
        factory
    )

    monkeypatch.setattr(
        bot,
        "activity_buffer",
        None
    )

    monkeypatch.setattr(
        bot.client,
        "run",
        Mock()
    )

    bot.main()

    factory.assert_called_once_with()

    assert bot.activity_buffer is buffer


def test_main_starts_discord_client(
    monkeypatch
):

    monkeypatch.setattr(
        bot,
        "ActivityBuffer",
        Mock()
    )

    monkeypatch.setattr(
        bot,
        "activity_buffer",
        None
    )

    run = Mock()

    monkeypatch.setattr(
        bot.client,
        "run",
        run
    )

    bot.main()

    run.assert_called_once_with(
        "test-token"
    )

EXPECTED_ONTOLOGY_COMMANDS = {
    "ontology",
    "ontology_health",
    "object_search",
    "object",
    "object_children",
    "object_parent",
    "object_descendants",
    "object_observation_types",
    "object_observations",
    "object_chart",
    "object_graph"
}


@pytest.mark.parametrize(
    "command_name",
    sorted(EXPECTED_ONTOLOGY_COMMANDS)
)
def test_ontology_command_registered(
    command_name
):

    command = bot.tree.get_command(
        command_name
    )

    assert command is not None

    assert callable(
        command.callback
    )


@pytest.mark.parametrize(
    "command_name",
    [
        "status",
        "health",
        "statistics",
        "activity",
        "trends",
        "coverage",
        "servers",
        "server_activity",
        "overview",
        "server_coverage",
        "queue"
    ]
)
def test_existing_command_registered(
    command_name
):

    assert bot.tree.get_command(
        command_name
    ) is not None


def test_no_duplicate_command_names():

    names = [
        command.name
        for command in bot.tree.get_commands()
    ]

    assert len(names) == len(set(names))
