import discord
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

class Example(commands.Cog):
    def __init__(self, client):
        self.client = client

    group = app_commands.Group(name="example", description="a group of example functions for reference and testing")

    @group.command(name="hello", description="say hello")
    async def sayHello(self, interaction: discord.Interaction):
        await interaction.response.send_message("Hi there")

    @group.command(name="printer", description="I will print whatever you give me")
    async def printer(self, interaction: discord.Interaction, printer: str):
        await interaction.response.send_message(printer)

    @group.command(name="embed", description="Embed demo")
    async def embedDemo(self, interaction: discord.Interaction):
        embed = discord.Embed(title="I am a title", url="https://www.youtube.com", description="I am the description", color=discord.Color.red())
        embed.set_thumbnail(url="https://mizuumi.wiki/images/thumb/f/fe/UNI2_Logo.png/150px-UNI2_Logo.png")
        embed.add_field(name="Field 1 Title", value="this is a field title", inline=False)
        embed.add_field(name="Field 2 Title", value="this is another field title")
        embed.set_footer(text="footer text")
        embed.set_author(name=interaction.user.name, url="https://www.youtube.com", icon_url="https://mizuumi.wiki/images/thumb/f/fe/UNI2_Logo.png/150px-UNI2_Logo.png")
        await interaction.response.send_message(embed=embed)
        
    @group.command(name="button", description="Displaying a button")
    async def buttonDisplay(self, interaction: discord.Interaction):
        await interaction.response.send_message(view=View())
    
    @group.command(name="menu", description="Displaying a dropdown menu")
    async def myMenu(self, interaction: discord.Interaction):
        await interaction.response.send_message(view=MenuView())
    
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

        super().__init__(placeholder="Please select an option:", min_values=1, max_values=1, options=options)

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

    

async def setup(client):
    await client.add_cog(Example(client), guild=TEST_GUILD)