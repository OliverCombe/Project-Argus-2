
import discord
import os
import httpx

from discord import app_commands
from dotenv import load_dotenv
from api_client import get

load_dotenv()


class ArgusClient(discord.Client):
    async def setup_hook(self):
        guild = discord.Object(
            id=int(os.getenv("DISCORD_GUILD_ID"))
        )

        tree.copy_global_to(guild=guild)
        synced = await tree.sync(guild=guild)

        print(f"Synced {len(synced)} commands")

        for command in synced:
            print(f"Registered: /{command.name}")


client = ArgusClient(
    intents=discord.Intents.default()
)

tree = app_commands.CommandTree(client)


@client.event
async def on_ready():
    print(f"ARGUS online: {client.user}")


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


client.run(os.getenv("DISCORD_TOKEN"))
