import discord
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
from supported_games import SupportedGames, getGameData, createOptionList
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))
  

class Wiki(commands.Cog):
    def __init__(self, client):
        self.client = client

    group = app_commands.Group(name="wiki", description="commands for retrieving information from relevant wikis")

    @group.command(name="getmovedata", description="Gets detailed move data for a character from the relevant wiki (e.g. Dustloop, Mizuumi)")
    async def getMoveData(self, interaction: discord.Interaction, game_title: SupportedGames):
        await interaction.response.send_message(view=WikiMenuLayout(getGameData(game_title)))

class CharacterSelect(discord.ui.Select):
    def __init__(self, game_data):
        options = createOptionList(1, game_data)
        super().__init__(placeholder="Pick a Character...", options=options)

    async def callback(self, interaction: discord.Interaction):
        self.view.selected_char = self.values[0]
        await interaction.response.defer()

class CharTypeSelect(discord.ui.Select):
    def __init__(self, game_data):
        options = createOptionList(2, game_data)
        super().__init__(placeholder="Pick a Type...", options=options)

    async def callback(self, interaction: discord.Interaction):
        self.view.selected_type = self.values[0]
        await interaction.response.defer()

class SubmitButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=discord.ButtonStyle.success)

    async def callback(self, interaction: discord.Interaction):
        char = self.view.selected_char
        char_type = self.view.selected_type

        if not char and not char_type:
            await interaction.response.send_message(
                "Please make your selections before submitting.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"Submitted! Character: **{char}**, Type: **{char_type}**",
            ephemeral=True
        )

class WikiMenuLayout(discord.ui.LayoutView):
    def __init__(self, game_data):
        super().__init__()

        self.selected_char = None
        self.selected_type = None

        container = discord.ui.Container(accent_color=discord.Colour.blurple())
        container.add_item(discord.ui.TextDisplay(f"## {game_data['name']}\nSelect a character below."))
        container.add_item(discord.ui.Separator())
        
        char = CharacterSelect(game_data)
        if char.options:
            container.add_item(discord.ui.ActionRow(char))

        char_type = CharTypeSelect(game_data)
        if char_type.options:
            container.add_item(discord.ui.ActionRow(char_type))

        container.add_item(discord.ui.ActionRow(SubmitButton()))
        
        self.add_item(container)

async def setup(client):
    await client.add_cog(Wiki(client), guild=TEST_GUILD)
