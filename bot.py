
import discord
import os
import sqlite3
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

class ArgusClient(discord.Client):
    async def setup_hook(self):
        await tree.sync()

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
        "ARGUS is operational."
    )


@tree.command(
    name="statistics",
    description="Retrieve ARGUS database statistics"
)
async def statistics(interaction: discord.Interaction):
    with sqlite3.connect("argus.db") as db:
        count = db.execute(
            "SELECT COUNT(*) FROM events"
        ).fetchone()[0]

    await interaction.response.send_message(
        f"Total recorded events: {count}",
        ephemeral=True
    )


client.run(os.getenv("DISCORD_TOKEN"))
