
import discord
import os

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

client.run(os.getenv("DISCORD_TOKEN"))
