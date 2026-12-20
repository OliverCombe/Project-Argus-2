import asyncio

from api_client import get
from config import REPORTING_GUILDS, is_reporting_guild


async def get_server_activity(guild_id, period="24h"):

    if not is_reporting_guild(guild_id):

        raise PermissionError(
            "Server is not authorized for central reporting."
        )

    return await get(
        f"/reporting/discord/activity/{guild_id}?period={period}"
    )


async def get_server_trends(guild_id, period="7d"):

    if not is_reporting_guild(guild_id):

        raise PermissionError(
            "Server is not authorized for central reporting."
        )

    return await get(
        f"/reporting/discord/trends/{guild_id}?period={period}"
    )


async def get_server_coverage(guild_id, period="24h"):

    if not is_reporting_guild(guild_id):

        raise PermissionError(
            "Server is not authorized for central reporting."
        )

    return await get(
        f"/reporting/discord/coverage/{guild_id}?period={period}"
    )


async def get_overview(period="24h"):

    guild_ids = sorted(REPORTING_GUILDS)

    results = await asyncio.gather(
        *[
            get_server_activity(guild_id, period)
            for guild_id in guild_ids
        ],
        return_exceptions=True
    )

    servers = []
    failures = []

    for guild_id, result in zip(guild_ids, results):

        if isinstance(result, Exception):

            failures.append(str(guild_id))
            continue

        servers.append({
            "guild_id": str(guild_id),
            "messages": result["total_messages"]
        })

    servers.sort(
        key=lambda server: server["messages"],
        reverse=True
    )

    return {
        "period": period,
        "total_messages": sum(
            server["messages"]
            for server in servers
        ),
        "servers": servers,
        "failed_servers": failures
    }
