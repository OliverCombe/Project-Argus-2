import pytest

import config
import operations


@pytest.fixture
def reporting_config(monkeypatch):

    monkeypatch.setattr(
        config,
        "CONTROL_GUILD_ID",
        999999
    )

    monkeypatch.setattr(
        config,
        "OPERATOR_IDS",
        frozenset({123456})
    )

    monkeypatch.setattr(
        config,
        "REPORTING_GUILDS",
        frozenset({111111, 222222})
    )

    monkeypatch.setattr(
        operations,
        "REPORTING_GUILDS",
        frozenset({111111, 222222})
    )


def test_authorized_operator(reporting_config):

    assert config.is_authorized_operator(
        999999, 123456
    )


def test_unauthorized_operator(reporting_config):

    assert not config.is_authorized_operator(
        999999, 654321
    )


def test_wrong_control_server(reporting_config):

    assert not config.is_authorized_operator(
        111111, 123456
    )


def test_direct_message_denied(reporting_config):

    assert not config.is_authorized_operator(
        None, 123456
    )


def test_reporting_guild(reporting_config):

    assert config.is_reporting_guild(111111)


def test_unapproved_reporting_guild(reporting_config):

    assert not config.is_reporting_guild(333333)


@pytest.mark.asyncio
async def test_unauthorized_activity_query(
    reporting_config
):

    with pytest.raises(PermissionError):

        await operations.get_server_activity(
            333333
        )


@pytest.mark.asyncio
async def test_overview(
    reporting_config,
    monkeypatch
):

    async def mock_get(endpoint):

        if "/111111?" in endpoint:

            return {"total_messages": 100}

        return {"total_messages": 200}

    monkeypatch.setattr(
        operations,
        "get",
        mock_get
    )

    result = await operations.get_overview()

    assert result["total_messages"] == 300

    assert len(result["servers"]) == 2

    assert result["failed_servers"] == []


@pytest.mark.asyncio
async def test_partial_overview(
    reporting_config,
    monkeypatch
):

    async def mock_get(endpoint):

        if "/111111?" in endpoint:

            raise RuntimeError("Unavailable")

        return {"total_messages": 200}

    monkeypatch.setattr(
        operations,
        "get",
        mock_get
    )

    result = await operations.get_overview()

    assert result["total_messages"] == 200

    assert result["failed_servers"] == ["111111"]
