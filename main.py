from http import client

import discord
from discord.ext import commands
from enum import Enum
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
        handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')
        formatter = logging.Formatter('%(asctime)s:%(levelname)s:%(name)s: %(message)s')
        handler.setFormatter(formatter)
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

client = Client(command_prefix="!", intents=intents, help_command=None)

async def load():
    for filename in os.listdir("./cogs"):
        if filename.endswith(".py"):
            await client.load_extension(f"cogs.{filename[:-3]}")

async def main():
    async with client:
        await load()
        await client.start(token)

asyncio.run(main())