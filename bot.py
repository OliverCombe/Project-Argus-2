import asyncio

from analytics import (
    analyze_activity,
    generate_activity_chart
)
from config import (
    ALLOWED_GUILDS,
    is_authorized_guild
)
import discord
import os
import httpx
from discord.ext import tasks
from ingestion import ActivityBuffer

from discord import app_commands
from dotenv import load_dotenv
from api_client import get, post

load_dotenv()

    
class ArgusClient(discord.Client):

    async def setup_hook(self):

        # Register commands in authorized servers
        for guild_id in sorted(ALLOWED_GUILDS):

            guild = discord.Object(id=guild_id)

            tree.copy_global_to(guild=guild)

            synced = await tree.sync(guild=guild)

            print(
                f"Synced {len(synced)} commands "
                f"to guild {guild_id}"
            )


activity_buffer = ActivityBuffer()
print("Queue database:", activity_buffer.db_path)

client = ArgusClient(
    intents=discord.Intents.default()
)

tree = app_commands.CommandTree(client)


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

    except Exception as error:

        print(
            "Failed to persist aggregate activity:",
            repr(error)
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

    try:

        data = await get(
            f"/discord/trends/{interaction.guild.id}"
            f"?period={period}"
        )

        timeline = data["timeline"]

        analysis = analyze_activity(timeline)

        chart = await asyncio.to_thread(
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
            file=file
        )

    except httpx.HTTPError:
        await interaction.followup.send(
            "Unable to retrieve historical trends."
        )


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
                f"{guild.id}: {error}"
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

client.run(os.getenv("DISCORD_TOKEN"))
