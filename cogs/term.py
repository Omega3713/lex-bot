import discord
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

class Term(commands.Cog):
    def __init__(self, client):
        self.client = client

    group = app_commands.Group(name="term", description="commands for retrieving information from the fighting game glossary")

    @app_commands.command(name="findterminology", description="Searches fighting game glossary to find definition of fighting game term")
    async def getTerminology(self, interaction: discord.Interaction):
        await interaction.response.send_message("Not yet implemented")

async def setup(client):
    await client.add_cog(Term(client), guild=TEST_GUILD)