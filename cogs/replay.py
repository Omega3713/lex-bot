import discord
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

class Replay(commands.Cog):
    def __init__(self, client):
        self.client = client

    group = app_commands.Group(name="replay", description="commands for retrieving information from relevant fighting game replay sites")

    @group.command(name="get", description="Gets a list of fighting game replays filtered different factors from replay database")
    async def getReplay(self, interaction: discord.Interaction):
        await interaction.response.send_message("Not yet implemented")

async def setup(client):
    await client.add_cog(Replay(client), guild=TEST_GUILD)