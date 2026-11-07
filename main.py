from http import client

import discord
from discord.ext import commands
from discord import app_commands
import logging
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

# Set up discord client
class Client(commands.Bot):
    """A custom Discord client serving as the main bot instance."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.logger = logging.getLogger('discord')
        self.logger.setLevel(logging.DEBUG)
        handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')
        handler.setFormatter(logging.Formatter('%(asctime)s:%(levelname)s:%(name)s: %(message)s'))
        self.logger.addHandler(handler)

    async def on_ready(self):
        """Event handler called when the bot is ready."""
        self.logger.info(f'Logged in as {self.user} (ID: {self.user.id})')
        self.logger.info('------')

        try:
            synced = await self.tree.sync(guild=TEST_GUILD)
            print(f'Synced {len(synced)} commands to guild {TEST_GUILD.id}')

        except Exception as e:
            print(f'Error syncing commands: {e}')


intents = discord.Intents.default()
intents.message_content = True
intents.members = True

client = Client(command_prefix="!", intents=intents)

@client.tree.command(name="hello", description="say hello", guild=TEST_GUILD)
async def sayHello(interaction: discord.Interaction):
    await interaction.response.send_message("Hi there")

@client.tree.command(name="printer", description="I will print whatever you give me", guild=TEST_GUILD)
async def printer(interaction: discord.Interaction, printer: str):
    await interaction.response.send_message(printer)

@client.tree.command(name="embed", description="Embed demo", guild=TEST_GUILD)
async def embedDemo(interaction: discord.Interaction):
    embed = discord.Embed(title="I am a title", url="https://www.youtube.com", description="I am the description", color=discord.Color.red())
    embed.set_thumbnail(url="https://mizuumi.wiki/images/thumb/f/fe/UNI2_Logo.png/150px-UNI2_Logo.png")
    embed.add_field(name="Field 1 Title", value="this is a field title", inline=False)
    embed.add_field(name="Field 2 Title", value="this is another field title")
    embed.set_footer(text="footer text")
    embed.set_author(name=interaction.user.name, url="https://www.youtube.com", icon_url="https://mizuumi.wiki/images/thumb/f/fe/UNI2_Logo.png/150px-UNI2_Logo.png")
    await interaction.response.send_message(embed=embed)

class View(discord.ui.View):
    @discord.ui.button(label="Click me!", style=discord.ButtonStyle.red, emoji="⭕")
    async def button_callback(self, button, interaction):
        await button.response.send_message("You have clicked the button!")
    
    @discord.ui.button(label="2nd", style=discord.ButtonStyle.blurple, emoji="⭕")
    async def two_button_callback(self, button, interaction):
        await button.response.send_message("You have clicked the 2nd button!")
    
    @discord.ui.button(label="3rd", style=discord.ButtonStyle.green, emoji="⭕")
    async def three_button_callback(self, button, interaction):
        await button.response.send_message("You have clicked the 3rd button!")

@client.tree.command(name="button", description="Displaying a button", guild=TEST_GUILD)
async def buttonDisplay(interaction: discord.Interaction):
    await interaction.response.send_message(view=View())

class Menu(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="Option 1",
                description="This is option 1",
                emoji="⭕"
            ),

            discord.SelectOption(
                label="Option 2",
                description="This is option 2",
                emoji="⭕"
            ),
            
            discord.SelectOption(
                label="Option 3",
                description="This is option 3",
                emoji="⭕"
            )
        ]

        super.__init__(placeholder="Please select an option:", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "Option 1":
            await interaction.response.send_message("You picked option 1")
            
        if self.values[0] == "Option 2":
            await interaction.response.send_message("You picked option 2")
        
        if self.values[0] == "Option 3":
            await interaction.response.send_message("You picked option 3")


class MenuView(discord.ui.View):
    def __init__(self):
        super().__init__()
        self.add_item(Menu())

@client.tree.command(name="menu", description="Displaying a dropdown menu", guild=TEST_GUILD)
async def myMenu(interaction: discord.Interaction):
    await interaction.response.send_message(view=MenuView())


client.run(token)

"""
bot = commands.Bot(command_prefix='!', intents=intents)

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user.name} ({bot.user.id})')
    print('------')

bot.run(token, log_handler=handler, log_level=logging.DEBUG)
"""
