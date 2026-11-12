import discord
import json
from discord.ext import commands
from discord import app_commands
from enum import Enum

class SupportedGames(Enum):
    GGACR = 1
    BBCF = 2
    GGST = 3
    MBAACC = 4
    MBTL = 5
    SF6 = 6
    SF3S = 7

def loadJson() -> dict:
    with open("game_info.json") as f:
        return json.load(f)

def getGameData(game:SupportedGames) -> dict:
    gameList = loadJson()
    
    for value in gameList["games"]:
            if game.value == value["id"]:
                return value
    return {}
    
 
def createCharList(game_data) -> list[discord.SelectOption]:
    option = []
    for i in range(len(game_data["characters"])):
        option.append(discord.SelectOption(label=game_data["characters"][i]))
    return option

def createTypeList(game_data) -> list[discord.SelectOption]:
    option = []
    for i in range(len(game_data["char_type"])):
        option.append(discord.SelectOption(label=game_data["char_type"][i]))
    return option

def createOptionList(type:int, game_data:dict) -> list[discord.SelectOption]:
    if not game_data:
        return []

    return createTypeList(game_data) if type == 2 else createCharList(game_data)