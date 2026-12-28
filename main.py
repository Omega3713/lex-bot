from http import client
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv
import asyncio
import logging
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
        discord.utils.setup_logging(level=logging.INFO)
        self.logger = logging.getLogger('discord')
        self.logger.setLevel(logging.DEBUG)
        handler = logging.FileHandler(filename='logs/discord.log', encoding='utf-8', mode='w')
        formatter = logging.Formatter('%(asctime)s:%(levelname)s:%(name)s: %(message)s')
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        self.app_emojis: dict[str, str] = {}
        self._emojis_loaded = False

    async def setup_hook(self):
        """Runs before Cogs load; fetches Developer Portal Application Emojis immediately."""
        await self.refresh_app_emojis()

    async def refresh_app_emojis(self):
        try:
            emojis = await self.fetch_application_emojis()
            self.app_emojis = {e.name.lower(): str(e) for e in emojis}
            self._emojis_loaded = True
            self.logger.info(f'Loaded {len(self.app_emojis)} application emojis.')
        except discord.HTTPException as e:
            self.logger.error(f'Failed to fetch application emojis: {e}')
        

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

client = Client(command_prefix="!", owner_id=570992075344969738, application_id=1557073021955477514, intents=intents, help_command=None)

async def cog_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    cogs = [
        filename[:-3]
        for filename in os.listdir("./cogs")
        if filename.endswith(".py") and not filename.startswith("_")
    ]
    return [
        app_commands.Choice(name=cog, value=cog)
        for cog in cogs
        if current.lower() in cog.lower()
    ][:25]

@client.tree.command(
    name="reload",
    description="Reload a bot Cog without restarting",
    guild=TEST_GUILD,
)
@app_commands.describe(cog="Select the Cog to reload")
@app_commands.autocomplete(cog=cog_autocomplete)
async def reload_cog(interaction: discord.Interaction, cog: str):
    if not await interaction.client.is_owner(interaction.user):
        await interaction.response.send_message(
            "Only the bot owner can use this command.", ephemeral=True
        )
        return

    try:
        await interaction.client.reload_extension(f"cogs.{cog}")
        await interaction.response.send_message(
            f"Reloaded `cogs.{cog}` successfully.", ephemeral=True
        )
    except commands.ExtensionNotLoaded:
        await interaction.client.load_extension(f"cogs.{cog}")
        await interaction.response.send_message(
            f"Loaded `cogs.{cog}` for the first time.", ephemeral=True
        )
    except Exception as e:
        await interaction.response.send_message(
            f"Failed to reload `cogs.{cog}`:\n```py\n{e}\n```", ephemeral=True
        )

async def load():
    for filename in os.listdir("./cogs"):
        if filename.endswith(".py"):
            await client.load_extension(f"cogs.{filename[:-3]}")

async def main():
    async with client:
        await load()
        await client.start(token)

asyncio.run(main())