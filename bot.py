import asyncio
import os
from typing import Optional

import discord
import httpx
from discord import app_commands
from discord.ext import tasks

from analytics import analyze_activity, generate_activity_chart
from api_client import get, post
from config import (
    ALLOWED_GUILDS,
    CONTROL_GUILD_ID,
    REPORTING_GUILDS,
    is_authorized_guild,
    is_authorized_operator,
    is_reporting_guild,
)
from ingestion import ActivityBuffer
from ontology.graph_visualization import generate_hierarchy_chart
from ontology.operations import OntologyOperations
from ontology.presentation import (
    build_graph_embed,
    build_object_choices,
    build_object_embed,
    build_observation_types_embed,
    build_observations_embed,
    build_overview_embed,
    build_parent_embed,
    build_search_embed,
)
from ontology.visualization import generate_observation_chart
from operations import (
    get_overview,
    get_server_activity,
    get_server_coverage,
)
from rendering import RenderingBusyError, RenderingService, RenderingTimeoutError


class ArgusClient(discord.Client):

    async def setup_hook(self):

        central_commands = {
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
            "object_graph",
        }

        registered_commands = tree.get_commands()

        guild_ids = set(ALLOWED_GUILDS)

        if CONTROL_GUILD_ID:

            guild_ids.add(CONTROL_GUILD_ID)

        for guild_id in sorted(guild_ids):

            guild = discord.Object(id=guild_id)

            tree.clear_commands(guild=guild)

            for command in registered_commands:

                if command.name in central_commands:

                    if guild_id != CONTROL_GUILD_ID:
                        continue

                elif guild_id not in ALLOWED_GUILDS:

                    continue

                tree.add_command(
                    command,
                    guild=guild,
                    override=True
                )

            synced = await tree.sync(guild=guild)

            print(
                f"Synced {len(synced)} commands "
                f"to guild {guild_id}"
            )


activity_buffer = None

rendering_service = RenderingService()
ontology_operations = OntologyOperations()

client = ArgusClient(
    intents=discord.Intents.default()
)

tree = app_commands.CommandTree(client)

async def require_operator(interaction):

    if not is_authorized_operator(
        interaction.guild_id,
        interaction.user.id
    ):

        await interaction.response.send_message(
            "You are not authorized to access "
            "ARGUS centralized operations.",
            ephemeral=True
        )

        return False

    return True


def server_name(guild_id):

    guild = client.get_guild(int(guild_id))

    if guild is None:

        return str(guild_id)

    return guild.name


async def server_autocomplete(
    interaction: discord.Interaction,
    current: str
):

    if not is_authorized_operator(
        interaction.guild_id,
        interaction.user.id
    ):

        return []

    choices = []

    for guild_id in sorted(REPORTING_GUILDS):

        name = server_name(guild_id)

        if (
            current.lower() in name.lower()
            or current in str(guild_id)
        ):

            choices.append(
                app_commands.Choice(
                    name=name[:100],
                    value=str(guild_id)
                )
            )

    return choices[:25]

@client.event
async def on_ready():

    print(f"ARGUS online as {client.user}")

    if not flush_activity.is_running():
        flush_activity.start()

    if not send_heartbeats.is_running():
        send_heartbeats.start()



@tree.command(
    name="status",
    description="Check ARGUS system status"
)
async def status(interaction: discord.Interaction):
    await interaction.response.send_message(
        "ARGUS is operational.",
        ephemeral=True
    )


@tree.command(
    name="health",
    description="Check ARGUS backend connectivity"
)
async def health(interaction: discord.Interaction):

    if not await require_operator(interaction):
        return

    await interaction.response.defer(ephemeral=True)

    try:
        data = await get("/")

        await interaction.followup.send(
            f"Backend: {data['status']}\n"
            f"Version: {data['version']}"
        )

    except httpx.HTTPError:
        await interaction.followup.send(
            "Backend connection failed."
        )


@tree.command(
    name="statistics",
    description="Retrieve ARGUS database statistics"
)
@app_commands.default_permissions(manage_guild=True)
async def statistics(interaction: discord.Interaction):

    if not await require_operator(interaction):
        return
    
    if not interaction.guild or not interaction.permissions.manage_guild:
        await interaction.response.send_message(
            "Insufficient permissions.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:
        data = await get("/statistics")

        embed = discord.Embed(
            title="ARGUS | Database Statistics",
            color=0x263D56
        )

        embed.add_field(
            name="Total recorded events",
            value=str(data["total_events"]),
            inline=False
        )

        for event_type, count in data["breakdown"].items():
            embed.add_field(
                name=event_type.replace("_", " ").title(),
                value=str(count),
                inline=True
            )

        embed.set_footer(
            text="ARGUS Intelligence System"
        )

        await interaction.followup.send(embed=embed)

    except httpx.HTTPError:
        await interaction.followup.send(
            "Unable to retrieve database statistics."
        )




@client.event
async def on_message(message):

    if message.author.bot:
        return

    if message.guild is None:
        return

    if not is_authorized_guild(message.guild.id):
        return

    print("Authorized message event received")

    try:

        await asyncio.to_thread(
            activity_buffer.record,
            message.guild.id,
            message.channel.id
        )

        print("Activity successfully persisted")

    except Exception as error:  # noqa: BLE001 - Isolate event failures without disclosing exception details.

        print(
            "Failed to persist aggregate activity:",
            type(error).__name__
        )





@tree.command(
    name="activity",
    description="Retrieve historical Discord server activity"
)
@app_commands.default_permissions(manage_guild=True)
@app_commands.choices(period=[
    app_commands.Choice(name="Current hour", value="1h"),
    app_commands.Choice(name="24 hourly buckets", value="24h"),
    app_commands.Choice(name="7 days", value="7d"),
    app_commands.Choice(name="30 days", value="30d"),
    app_commands.Choice(name="All time", value="all")
])
async def activity(
    interaction: discord.Interaction,
    period: str = "all"
):

    
    if (
        not interaction.guild
        or not interaction.permissions.manage_guild
        or not is_authorized_guild(
            interaction.guild.id
        )
    ):
        await interaction.response.send_message(
            "Insufficient permissions.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:
        data = await get(
            f"/discord/activity/{interaction.guild.id}"
            f"?period={period}"
        )

        embed = discord.Embed(
            title="ARGUS | Server Activity",
            description=f"Reporting period: {period}",
            color=0x263D56
        )

        embed.add_field(
            name="Total recorded messages",
            value=f"{data['total_messages']:,}",
            inline=False
        )

        for channel in data["channels"][:20]:

            channel_id = channel["channel_id"]
            count = channel["messages"]

            percentage = (
                count / data["total_messages"] * 100
                if data["total_messages"] else 0
            )

            embed.add_field(
                name=f"Channel {channel_id}",
                value=(
                    f"<#{channel_id}>\n"
                    f"{count:,} messages ({percentage:.1f}%)"
                ),
                inline=False
            )

        embed.set_footer(
            text="ARGUS Intelligence System | UTC"
        )

        await interaction.followup.send(embed=embed)

    except httpx.HTTPError:
        await interaction.followup.send(
            "Unable to retrieve activity."
        )


@tree.command(
    name="trends",
    description="Generate historical activity analysis"
)
@app_commands.default_permissions(manage_guild=True)
@app_commands.choices(period=[
    app_commands.Choice(name="24 hours", value="24h"),
    app_commands.Choice(name="7 days", value="7d"),
    app_commands.Choice(name="30 days", value="30d")
])
async def trends(
    interaction: discord.Interaction,
    period: str = "7d"
):

    
    if (
        not interaction.guild
        or not interaction.permissions.manage_guild
        or not is_authorized_guild(
            interaction.guild.id
        )
    ):
        await interaction.response.send_message(
            "Insufficient permissions.",
            ephemeral=True
        )
        return


    await interaction.response.defer(ephemeral=True)

    chart = None
    file = None

    try:

        data = await get(
            f"/discord/trends/{interaction.guild.id}"
            f"?period={period}"
        )

        timeline = data["timeline"]

        analysis = analyze_activity(timeline)

        chart = await rendering_service.render(
            generate_activity_chart,
            timeline,
            period
        )

        file = discord.File(
            chart,
            filename="argus_trends.png"
        )

        embed = discord.Embed(
            title="ARGUS | Activity Intelligence",
            description=f"Reporting period: {period}",
            color=0x263D56
        )

        def format_metric(value):

            if value is None:
                return "Insufficient data"

            return f"{value:,.2f}"

        metrics = {
            "Total recorded messages": (
                f"{analysis['total']:,}"
            ),

            "Reliable recorded messages": (
                f"{analysis['reliable_total']:,}"
            ),

            "Hourly mean": format_metric(
                analysis["mean"]
            ),

            "Hourly median": format_metric(
                analysis["median"]
            ),

            "Standard deviation": format_metric(
                analysis["standard_deviation"]
            ),

            "Peak hourly activity": format_metric(
                analysis["peak_messages"]
            ),

            "Peak time": (
                analysis["peak_time"]
                or "No reliable peak"
            ),

            "Reliable observations": (
                f"{analysis['reliable_hours']}/"
                f"{analysis['total_hours']}"
            ),

            "Reliable observation rate": (
                f"{analysis['reliable_percentage']:.2f}%"
            )
        }

        for name, value in metrics.items():
            embed.add_field(
                name=name,
                value=value,
                inline=True
            )
        
        quality = analysis["quality_counts"]

        embed.add_field(
            name="Observation quality",
            value=(
                f"Reliable: {quality['reliable']}\n"
                f"Partial: {quality['partial']}\n"
                f"Insufficient: {quality['insufficient']}\n"
                f"Unknown: {quality['unknown']}"
            ),
            inline=False
        )

        embed.set_image(
            url="attachment://argus_trends.png"
        )

        embed.set_footer(
            text=(
                "Statistics use reliable completed "
                "hours only | UTC"
            )
        )

        await interaction.followup.send(
            embed=embed,
            file=file,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except RenderingBusyError:
        await interaction.followup.send(
            "The rendering service is busy. Please try again shortly.",
            ephemeral=True
        )

    except RenderingTimeoutError:
        await interaction.followup.send(
            "Chart generation exceeded its time limit.",
            ephemeral=True
        )

    except httpx.HTTPError:
        await interaction.followup.send(
            "Unable to retrieve historical trends.",
            ephemeral=True
        )

    finally:
        if file is not None:
            file.close()
        if chart is not None:
            chart.close()


@tasks.loop(seconds=30)
async def flush_activity():

    await activity_buffer.flush()


@flush_activity.before_loop
async def before_flush_activity():

    await client.wait_until_ready()

@tasks.loop(seconds=60)
async def send_heartbeats():

    if not client.is_ready():
        return

    for guild in client.guilds:

        if not is_authorized_guild(guild.id):
            continue

        if guild.unavailable:
            continue

        try:

            await post("/discord/heartbeat", {
                "guild_id": str(guild.id)
            })

        except httpx.HTTPError as error:

            print(
                f"Heartbeat failed for guild "
                f"{guild.id}: {type(error).__name__}"
            )


@send_heartbeats.before_loop
async def before_heartbeats():

    await client.wait_until_ready()

@tree.command(
    name="coverage",
    description="Retrieve ARGUS collection coverage"
)
@app_commands.default_permissions(manage_guild=True)
@app_commands.choices(period=[
    app_commands.Choice(name="24 hours", value="24h"),
    app_commands.Choice(name="7 days", value="7d"),
    app_commands.Choice(name="30 days", value="30d")
])
async def coverage(
    interaction: discord.Interaction,
    period: str = "24h"
):

    if (
        not interaction.guild
        or not interaction.permissions.manage_guild
        or not is_authorized_guild(
            interaction.guild.id
        )
    ):
        await interaction.response.send_message(
            "Insufficient permissions.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:

        data = await get(
            f"/discord/coverage/{interaction.guild.id}"
            f"?period={period}"
        )

        percentage = data["coverage_percentage"]

        embed = discord.Embed(
            title="ARGUS | Collection Coverage",
            description=f"Reporting period: {period}",
            color=0x263D56
        )

        embed.add_field(
            name="Estimated coverage",
            value=f"{percentage:.2f}%",
            inline=False
        )

        embed.add_field(
            name="Recorded heartbeats",
            value=f"{data['total_heartbeats']:,}"
        )

        embed.add_field(
            name="Expected heartbeats",
            value=f"{data['expected_heartbeats']:,}"
        )

        embed.set_footer(
            text="Completed hours only | UTC"
        )

        await interaction.followup.send(embed=embed)

    except httpx.HTTPError:

        await interaction.followup.send(
            "Unable to retrieve collection coverage."
        )

@tree.command(
    name="servers",
    description="List ARGUS reporting servers"
)
async def servers(interaction: discord.Interaction):

    if not await require_operator(interaction):
        return

    embed = discord.Embed(
        title="ARGUS | Reporting Servers",
        color=discord.Color.dark_blue()
    )

    lines = []

    for guild_id in sorted(REPORTING_GUILDS):

        guild = client.get_guild(guild_id)

        available = (
            guild is not None
            and not guild.unavailable
        )

        status = (
            "Available" if available else "Unavailable"
        )

        lines.append(
            f"**{server_name(guild_id)}**\n"
            f"`{guild_id}` — {status}"
        )

    embed.description = (
        "\n\n".join(lines)[:4000]
        or "No reporting servers configured."
    )

    embed.set_footer(
        text=f"{len(REPORTING_GUILDS)} reporting servers"
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )

@tree.command(
    name="server_activity",
    description="Retrieve activity for a reporting server"
)
@app_commands.autocomplete(
    server=server_autocomplete
)
async def server_activity(
    interaction: discord.Interaction,
    server: str,
    period: str = "24h"
):

    if not await require_operator(interaction):
        return

    if not is_reporting_guild(server):

        await interaction.response.send_message(
            "Server is not authorized for reporting.",
            ephemeral=True
        )

        return

    if period not in ("1h", "24h", "7d", "30d", "all"):

        await interaction.response.send_message(
            "Valid periods: 1h, 24h, 7d, 30d, all.",
            ephemeral=True
        )

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = await get_server_activity(
            server,
            period
        )

        embed = discord.Embed(
            title=f"ARGUS | {server_name(server)}",
            description=f"Activity period: {period}",
            color=discord.Color.dark_blue()
        )

        total = result["total_messages"]

        embed.add_field(
            name="Total messages",
            value=f"{total:,}",
            inline=False
        )

        lines = []

        for channel in result["channels"][:20]:

            channel_id = int(channel["channel_id"])

            channel_object = client.get_channel(
                channel_id
            )

            name = (
                channel_object.name
                if channel_object
                else str(channel_id)
            )

            count = channel["messages"]

            percentage = (
                count / total * 100
                if total else 0
            )

            lines.append(
                f"#{name}: {count:,} "
                f"({percentage:.1f}%)"
            )

        embed.description += (
            "\n\n" + "\n".join(lines)[:3500]
        )

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "ARGUS could not retrieve server activity.",
            ephemeral=True
        )

@tree.command(
    name="overview",
    description="Display centralized activity overview"
)
async def overview(
    interaction: discord.Interaction,
    period: str = "24h"
):

    if not await require_operator(interaction):
        return

    if period not in ("1h", "24h", "7d", "30d", "all"):

        await interaction.response.send_message(
            "Invalid reporting period.",
            ephemeral=True
        )

        return

    await interaction.response.defer(
        ephemeral=True
    )

    result = await get_overview(period)

    embed = discord.Embed(
        title="ARGUS | Central Operations Overview",
        description=f"Reporting period: {period}",
        color=discord.Color.dark_blue()
    )

    total = result["total_messages"]

    embed.add_field(
        name="Total observed messages",
        value=f"{total:,}",
        inline=True
    )

    embed.add_field(
        name="Servers reporting",
        value=(
            f"{len(result['servers'])}/"
            f"{len(REPORTING_GUILDS)}"
        ),
        inline=True
    )

    lines = []

    for server in result["servers"]:

        count = server["messages"]

        percentage = (
            count / total * 100
            if total else 0
        )

        lines.append(
            f"**{server_name(server['guild_id'])}**: "
            f"{count:,} ({percentage:.1f}%)"
        )

    embed.description += (
        "\n\n" + "\n".join(lines)[:3000]
    )

    if result["failed_servers"]:

        embed.add_field(
            name="Warning",
            value=(
                "Some servers could not be queried. "
                "Totals are incomplete."
            ),
            inline=False
        )

    embed.set_footer(
        text="Observed activity; not adjusted for collection gaps"
    )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )

@tree.command(
    name="server_coverage",
    description="Retrieve server collection coverage"
)
@app_commands.autocomplete(
    server=server_autocomplete
)
async def server_coverage(
    interaction: discord.Interaction,
    server: str,
    period: str = "24h"
):

    if not await require_operator(interaction):
        return

    if not is_reporting_guild(server):

        await interaction.response.send_message(
            "Unauthorized reporting server.",
            ephemeral=True
        )

        return

    if period not in ("24h", "7d", "30d"):

        await interaction.response.send_message(
            "Valid periods: 24h, 7d, 30d.",
            ephemeral=True
        )

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = await get_server_coverage(
            server,
            period
        )

        embed = discord.Embed(
            title=f"ARGUS | {server_name(server)} Coverage",
            color=discord.Color.dark_blue()
        )

        embed.add_field(
            name="Collection coverage",
            value=f"{result['coverage_percentage']:.2f}%"
        )

        embed.add_field(
            name="Recorded heartbeats",
            value=f"{result['total_heartbeats']:,}"
        )

        embed.add_field(
            name="Expected heartbeats",
            value=f"{result['expected_heartbeats']:,}"
        )

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "Unable to retrieve collection coverage.",
            ephemeral=True
        )

@tree.command(
    name="queue",
    description="Inspect ARGUS ingestion queue"
)
async def queue_status(
    interaction: discord.Interaction
):

    if not await require_operator(interaction):
        return

    await interaction.response.defer(
        ephemeral=True
    )

    result = await asyncio.to_thread(
        activity_buffer.get_queue_statistics
    )

    embed = discord.Embed(
        title="ARGUS | Ingestion Queue",
        color=discord.Color.dark_blue()
    )

    for key, value in result.items():

        embed.add_field(
            name=key.replace("_", " ").title(),
            value=f"{value:,}",
            inline=True
        )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )

@tree.command(
    name="ontology_health",
    description="Inspect ARGUS ontology synchronization health"
)
async def ontology_health(
    interaction: discord.Interaction
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        status = await get("/system/ontology")

    except Exception:  # noqa: BLE001 - Isolate event failures without disclosing exception details.

        await interaction.followup.send(
            "Unable to retrieve ontology service status.",
            ephemeral=True
        )

        return

    colors = {
        "operational": discord.Color.green(),
        "initializing": discord.Color.orange(),
        "degraded": discord.Color.red()
    }

    embed = discord.Embed(
        title="ARGUS | Ontology Health",
        color=colors.get(
            status["status"],
            discord.Color.greyple()
        )
    )

    embed.add_field(
        name="Service Status",
        value=status["status"].upper(),
        inline=True
    )

    embed.add_field(
        name="Synchronization Active",
        value="Yes" if status["running"] else "No",
        inline=True
    )

    embed.add_field(
        name="Interval",
        value=f'{status["interval_seconds"]} seconds',
        inline=True
    )

    embed.add_field(
        name="Successful Runs",
        value=str(status["successful_runs"]),
        inline=True
    )

    embed.add_field(
        name="Failed Runs",
        value=str(status["failed_runs"]),
        inline=True
    )

    embed.add_field(
        name="Last Error",
        value="Synchronization failed" if status["last_error"] else "None",
        inline=True
    )

    embed.add_field(
        name="Last Attempt",
        value=status["last_attempt"] or "Not yet attempted",
        inline=False
    )

    embed.add_field(
        name="Last Successful Synchronization",
        value=status["last_success"] or "None",
        inline=False
    )

    result = status.get("last_result")

    if result:

        embed.add_field(
            name="Servers Removed",
            value=str(result.get("servers_removed", 0)),
            inline=True
        )

        embed.add_field(
            name="Channels Removed",
            value=str(result.get("channels_removed", 0)),
            inline=True
        )

        embed.add_field(
            name="Relationships Removed",
            value=str(result.get("relationships_removed", 0)),
            inline=True
        )
        
        embed.add_field(
            name="Servers Synchronized",
            value=str(result["servers_synchronized"]),
            inline=True
        )

        embed.add_field(
            name="Channels Synchronized",
            value=str(result["channels_synchronized"]),
            inline=True
        )

        embed.add_field(
            name="Data Sources Synchronized",
            value=str(result["data_sources_synchronized"]),
            inline=True
        )

    embed.set_footer(
        text="ARGUS Ontology | Operational Diagnostics"
    )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )

@tree.command(
    name="ontology",
    description="Display the authorized ARGUS ontology overview"
)
async def ontology_overview(
    interaction: discord.Interaction
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        summary = (
            await ontology_operations.get_overview()
        )

        embed = build_overview_embed(summary)

        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "Unable to retrieve the ontology overview.",
            ephemeral=True
        )

@tree.command(
    name="object_search",
    description="Search authorized ontology objects"
)
@app_commands.describe(
    query="Object name or external ID",
    object_type="Restrict results to an object type",
    page="Search results page"
)
@app_commands.choices(
    object_type=[
        app_commands.Choice(
            name="Platform",
            value="platform"
        ),
        app_commands.Choice(
            name="Server",
            value="server"
        ),
        app_commands.Choice(
            name="Channel",
            value="channel"
        ),
        app_commands.Choice(
            name="Data Source",
            value="data_source"
        )
    ]
)
async def object_search(
    interaction: discord.Interaction,
    query: app_commands.Range[str, 1, 200],
    object_type: Optional[str] = None,  # noqa: FA100 - runtime annotation on Python 3.9
    page: app_commands.Range[int, 1, 10000] = 1
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = (
            await ontology_operations.search_objects(
                query=query,
                object_type=object_type,
                page=page
            )
        )

        embed = build_search_embed(result)

        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except ValueError:

        await interaction.followup.send(
            "Invalid search parameters.",
            ephemeral=True
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "Unable to search the ontology.",
            ephemeral=True
        )

async def ontology_object_autocomplete(
    interaction: discord.Interaction,
    current: str
):

    if not is_authorized_operator(
        interaction.guild_id,
        interaction.user.id
    ):

        return []

    try:

        objects = (
            await ontology_operations.autocomplete_objects(
                current
            )
        )

        return build_object_choices(objects)

    except (httpx.HTTPError, ValueError):

        return []

@tree.command(
    name="object",
    description="Inspect an authorized ontology object"
)
@app_commands.describe(
    object_id="Select an ontology object"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def inspect_ontology_object(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100]
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = (
            await ontology_operations.inspect_object(
                object_id
            )
        )

        embed = build_object_embed(result)

        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:

            message = "Ontology object not found."

        else:

            message = (
                "Unable to retrieve the ontology object."
            )

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    except (httpx.HTTPError, ValueError):

        await interaction.followup.send(
            "Unable to inspect the ontology object.",
            ephemeral=True
        )

async def execute_graph_command(
    interaction,
    operation,
    embed_builder
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = await operation()

        embed = embed_builder(result)

        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:

            message = "Ontology object not found."

        else:

            message = (
                "Unable to retrieve ontology relationships."
            )

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    except (httpx.HTTPError, ValueError):

        await interaction.followup.send(
            "Unable to explore the ontology graph.",
            ephemeral=True
        )

@tree.command(
    name="object_children",
    description="Explore immediate ontology children"
)
@app_commands.describe(
    object_id="Select an ontology object",
    page="Results page"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def object_children(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100],
    page: app_commands.Range[int, 1, 10000] = 1
):

    await execute_graph_command(
        interaction,
        lambda: ontology_operations.get_children(
            object_id,
            page=page
        ),
        lambda result: build_graph_embed(
            result,
            "children"
        )
    )

@tree.command(
    name="object_parent",
    description="Retrieve an ontology object's parent"
)
@app_commands.describe(
    object_id="Select an ontology object"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def object_parent(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100]
):

    await execute_graph_command(
        interaction,
        lambda: ontology_operations.get_parent(
            object_id
        ),
        build_parent_embed
    )

@tree.command(
    name="object_descendants",
    description="Explore all descendants of an ontology object"
)
@app_commands.describe(
    object_id="Select an ontology object",
    page="Results page"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def object_descendants(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100],
    page: app_commands.Range[int, 1, 10000] = 1
):

    await execute_graph_command(
        interaction,
        lambda: ontology_operations.get_descendants(
            object_id,
            page=page
        ),
        lambda result: build_graph_embed(
            result,
            "descendants"
        )
    )

async def execute_observation_command(
    interaction,
    operation,
    embed_builder
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    try:

        result = await operation()

        embed = embed_builder(result)

        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:

            message = "Ontology object not found."

        elif error.response.status_code == 422:

            message = (
                "Unsupported observation request."
            )

        else:

            message = (
                "Unable to retrieve observations."
            )

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    except ValueError:

        await interaction.followup.send(
            "Invalid or unsupported observation request.",
            ephemeral=True
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "The observation service is unavailable.",
            ephemeral=True
        )

@tree.command(
    name="object_observation_types",
    description="Discover available ontology measurements"
)
@app_commands.describe(
    object_id="Select an ontology object"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def object_observation_types(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100]
):

    await execute_observation_command(
        interaction,
        lambda: ontology_operations.get_observation_types(
            object_id
        ),
        build_observation_types_embed
    )

@tree.command(
    name="object_observations",
    description="Analyze historical ontology observations"
)
@app_commands.describe(
    object_id="Select an ontology object",
    observation_type="Measurement to analyze",
    period="Historical observation period"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
@app_commands.choices(
    observation_type=[
        app_commands.Choice(
            name="Message Count",
            value="message_count"
        ),
        app_commands.Choice(
            name="Collection Coverage",
            value="collection_coverage"
        )
    ],
    period=[
        app_commands.Choice(
            name="24 Hours",
            value="24h"
        ),
        app_commands.Choice(
            name="7 Days",
            value="7d"
        ),
        app_commands.Choice(
            name="30 Days",
            value="30d"
        )
    ]
)
async def object_observations(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100],
    observation_type: str = "message_count",
    period: str = "7d"
):

    await execute_observation_command(
        interaction,
        lambda: ontology_operations.get_observations(
            object_id,
            observation_type=observation_type,
            period=period
        ),
        build_observations_embed
    )

@tree.command(
    name="object_chart",
    description="Visualize historical ontology observations"
)
@app_commands.describe(
    object_id="Select an ontology object",
    observation_type="Measurement to visualize",
    period="Historical observation period"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
@app_commands.choices(
    observation_type=[
        app_commands.Choice(
            name="Message Count",
            value="message_count"
        ),
        app_commands.Choice(
            name="Collection Coverage",
            value="collection_coverage"
        )
    ],
    period=[
        app_commands.Choice(
            name="24 Hours",
            value="24h"
        ),
        app_commands.Choice(
            name="7 Days",
            value="7d"
        ),
        app_commands.Choice(
            name="30 Days",
            value="30d"
        )
    ]
)
async def object_chart(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100],
    observation_type: str = "message_count",
    period: str = "7d"
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    chart = None

    try:

        result = await ontology_operations.get_observations(
            object_id,
            observation_type=observation_type,
            period=period
        )

        chart = await rendering_service.render(
            generate_observation_chart,
            result
        )

        embed = build_observations_embed(
            result
        )

        embed.set_image(
            url="attachment://observation.png"
        )

        file = discord.File(
            chart,
            filename="observation.png"
        )

        try:

            await interaction.followup.send(
                embed=embed,
                file=file,
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none()
            )

        finally:

            file.close()

    except RenderingBusyError:
        await interaction.followup.send(
            "The rendering service is busy. Please try again shortly.",
            ephemeral=True
        )

    except RenderingTimeoutError:
        await interaction.followup.send(
            "Chart generation exceeded its time limit.",
            ephemeral=True
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:

            message = "Ontology object not found."

        elif error.response.status_code == 422:

            message = "Unsupported observation request."

        else:

            message = "Unable to retrieve observations."

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    except ValueError:

        await interaction.followup.send(
            "Invalid or unsupported visualization request.",
            ephemeral=True
        )

    except httpx.HTTPError:

        await interaction.followup.send(
            "The observation service is unavailable.",
            ephemeral=True
        )

    finally:

        if chart is not None:

            chart.close()

@tree.command(
    name="object_graph",
    description="Visualize an ontology object's hierarchy"
)
@app_commands.describe(
    object_id="Select an ontology object",
    page="Hierarchy results page"
)
@app_commands.autocomplete(
    object_id=ontology_object_autocomplete
)
async def object_graph(
    interaction: discord.Interaction,
    object_id: app_commands.Range[str, 1, 100],
    page: app_commands.Range[int, 1, 10000] = 1
):

    if not await require_operator(interaction):

        return

    await interaction.response.defer(
        ephemeral=True
    )

    chart = None

    try:

        result = await ontology_operations.get_children(
            object_id,
            page=page
        )

        chart = await rendering_service.render(
            generate_hierarchy_chart,
            result
        )

        embed = build_graph_embed(
            result,
            "children"
        )

        embed.set_image(
            url="attachment://hierarchy.png"
        )

        file = discord.File(
            chart,
            filename="hierarchy.png"
        )

        try:

            await interaction.followup.send(
                embed=embed,
                file=file,
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none()
            )

        finally:

            file.close()

    except RenderingBusyError:
        await interaction.followup.send(
            "The rendering service is busy. Please try again shortly.",
            ephemeral=True
        )

    except RenderingTimeoutError:
        await interaction.followup.send(
            "Chart generation exceeded its time limit.",
            ephemeral=True
        )

    except httpx.HTTPStatusError as error:

        if error.response.status_code == 404:

            message = "Ontology object not found."

        else:

            message = "Unable to retrieve ontology hierarchy."

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    except (httpx.HTTPError, ValueError):

        await interaction.followup.send(
            "Unable to generate ontology hierarchy.",
            ephemeral=True
        )

    finally:

        if chart is not None:

            chart.close()

def main():

    from security.storage import private_creation

    private_creation()

    global activity_buffer

    activity_buffer = ActivityBuffer()

    print(
        "Queue database:",
        activity_buffer.db_path
    )

    from security.bot_token import read_token

    client.run(os.getenv("DISCORD_TOKEN") or read_token())


if __name__ == "__main__":

    main()
