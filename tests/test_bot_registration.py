from unittest.mock import AsyncMock, Mock

import pytest

import bot


CENTRAL_COMMANDS = {
    "servers",
    "server_activity",
    "overview",
    "server_coverage",
    "queue",
    "health",
    "statistics",
    "ontology_health",
    "ontology",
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


LOCAL_COMMANDS = {
    "status",
    "activity",
    "trends",
    "coverage"
}


@pytest.fixture
def registration(monkeypatch):

    registered = {}

    def add_command(command, *, guild, override=False):

        registered.setdefault(
            guild.id,
            set()
        ).add(command.name)

    def clear_commands(*, guild):

        registered[guild.id] = set()

    monkeypatch.setattr(
        bot.tree,
        "add_command",
        Mock(side_effect=add_command)
    )

    monkeypatch.setattr(
        bot.tree,
        "clear_commands",
        Mock(side_effect=clear_commands)
    )

    sync = AsyncMock(return_value=[])

    monkeypatch.setattr(
        bot.tree,
        "sync",
        sync
    )

    return registered, sync


async def test_control_guild_registration(
    registration
):

    registered, _ = registration

    await bot.client.setup_hook()

    assert registered[999999] == CENTRAL_COMMANDS


@pytest.mark.parametrize(
    "guild_id",
    [111111, 222222]
)
async def test_monitoring_guild_registration(
    registration,
    guild_id
):

    registered, _ = registration

    await bot.client.setup_hook()

    assert registered[guild_id] == LOCAL_COMMANDS


async def test_no_unexpected_guild_registration(
    registration
):

    registered, _ = registration

    await bot.client.setup_hook()

    assert set(registered) == {
        999999,
        111111,
        222222
    }


async def test_every_guild_synchronized(
    registration
):

    _, sync = registration

    await bot.client.setup_hook()

    assert sync.await_count == 3

    synchronized = {
        call.kwargs["guild"].id
        for call in sync.await_args_list
    }

    assert synchronized == {
        999999,
        111111,
        222222
    }


async def test_central_commands_not_exposed_locally(
    registration
):

    registered, _ = registration

    await bot.client.setup_hook()

    for guild_id in [111111, 222222]:

        assert not (
            registered[guild_id]
            & CENTRAL_COMMANDS
        )


async def test_combined_control_and_monitoring_guild(
    registration,
    monkeypatch
):

    registered, _ = registration

    monkeypatch.setattr(
        bot,
        "ALLOWED_GUILDS",
        frozenset({
            111111,
            222222,
            999999
        })
    )

    await bot.client.setup_hook()

    assert registered[999999] == (
        CENTRAL_COMMANDS | LOCAL_COMMANDS
    )


async def test_no_control_guild(
    registration,
    monkeypatch
):

    registered, _ = registration

    monkeypatch.setattr(
        bot,
        "CONTROL_GUILD_ID",
        0
    )

    await bot.client.setup_hook()

    assert set(registered) == {
        111111,
        222222
    }

    for commands in registered.values():

        assert commands == LOCAL_COMMANDS
