import discord
import io
import re
from PIL import Image
import requests
import difflib
import json
import asyncio
import textwrap
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
from scrapers.wiki_scraper import *
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

def parse_accent_colour(hex_str: str) -> discord.Color:
    if hex_str and hex_str.startswith("#"):
        return discord.Color.from_str(hex_str)
    return discord.Color.blurple()


class Wiki(commands.Cog):
    def __init__(self, client):
        self.client = client
        self.scrape_lock = asyncio.Lock()
        self.load_game_data()

    group = app_commands.Group(name="wiki", description="commands for retrieving information from relevant wikis")

    def load_game_data(self):
        with open("json/game_info.json") as f:
            jsonGameData = json.load(f)
            
        with open("json/scraped_info.json") as g:
            jsonScrapedData = json.load(g)   

        gameList = jsonGameData.get("games", []) if isinstance(jsonGameData, dict) else jsonGameData
        scrapedList = jsonScrapedData.get("games", []) if isinstance(jsonScrapedData, dict) else jsonScrapedData

        self.all_games = []
        self.games_by_code = {}

        for game in gameList:
            entry = {**game, "is_scraped": False}
            self.all_games.append(entry)
            self.games_by_code[entry["code"].upper()] = entry

        for game in scrapedList:
            if game["code"] not in self.games_by_code:
                entry = {**game, "is_scraped": True}
                self.all_games.append(entry)
                self.games_by_code[entry["code"].upper()] = entry

    def find_game_data(self, game_search):

        empty_game = {
            "id": len(self.all_games) + 1,
            "code": "",
            "name": game_search,
            "characters": [],
            "char_type": [],
            "accent_colour": "",
            "logo_url": "",
            "wiki_url": []
        }

        game_data = populateGameData(handleSearch(empty_game))
        print(game_data)
        
        if game_data["characters"] and game_data["code"]:
            scrapedGames = []

            gameExists = False
            for game in self.all_games:
                if game["is_scraped"] == True:
                    game.pop("is_scraped")
                    scrapedGames.append(game)
                if game["code"] == game_data["code"]:
                    gameExists = True
            
            if not gameExists:
                scrapedGames.append(game_data)
            
            with open("json/scraped_info.json", "w+") as f:
                json.dump({"games": scrapedGames},f, indent=4)
            
            return game_data
        else:
            return {}


    def format_choice_name(self, game: dict) -> str:
        suffix = "*" if game.get("is_scraped") else ""
        return f"{game['name']} ({game['code']}){suffix}"[:100]

    async def game_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        if not current.strip():
            return [
                app_commands.Choice(name=self.format_choice_name(g), value=g["code"])
                for g in self.all_games[:25]
            ]

        query = current.lower().strip()
        matched_codes = []

        for g in self.all_games:
            if query in g["code"].lower() or query in g["name"].lower():
                matched_codes.append(g["code"])

        search_pool = {}
        for g in self.all_games:
            search_pool[g["code"].lower()] = g["code"]
            search_pool[g["name"].lower()] = g["code"]

        for hit in difflib.get_close_matches(query, search_pool.keys(), n=25, cutoff=0.45):
            code = search_pool[hit]
            if code not in matched_codes:
                matched_codes.append(code)

        return [
            app_commands.Choice(
                name=self.format_choice_name(self.games_by_code[c]),
                value=c
            )
            for c in matched_codes[:25]
        ]


    @group.command(name="getmovedata", description="Gets detailed move data for a character from the relevant wiki (e.g. Dustloop, Mizuumi)")
    @app_commands.describe(
            game="Select a game by title or code (* indicates auto-scraped data)",
        )
    @app_commands.autocomplete(
            game=game_autocomplete,
        )
    async def getMoveData(self, interaction: discord.Interaction, game: str):
        game_data = self.games_by_code.get(game.upper())
        is_scraped_flow = False

        if not game_data:
            is_scraped_flow = True
            await interaction.response.send_message(
                f"Game `{game}` not found in cache. Scraping wiki data now...",
                ephemeral=True
            )
            async with self.scrape_lock:
                game_data = self.games_by_code.get(game.upper())
                if not game_data:
                    try:
                        scraped_data = await asyncio.to_thread(self.find_game_data, game)
                        self.load_game_data()
                    except Exception as e:
                        await interaction.edit_original_response(
                            content=f"An error occurred while scraping `{game}`: `{e}`"
                        )
                        return


                    if not scraped_data or scraped_data == {} or not scraped_data.get("code"):
                        await interaction.edit_original_response(
                            content=(
                                f"Could not find or scrape any wiki data for `{game}` "
                                "(try searching with the game abbreviation e.g. `GGST` or the full title)."
                            )
                        )
                        return

                    code_key = scraped_data["code"].upper()
                    game_data = self.games_by_code.get(code_key) or {**scraped_data, "is_scraped": True}

            await interaction.edit_original_response(
                content=f"Successfully scraped **{game_data['name']}** (`{game_data['code']}`)."
            )

        square_file = discord.utils.MISSING
        has_logo = False

        if game_data.get("logo_url"):
            square_file = await asyncio.to_thread(make_square_thumbnail, game_data["logo_url"], game_data["code"])
            has_logo = True

        view = WikiMenuLayout(game_data, has_logo=has_logo)

        if is_scraped_flow:
            await interaction.followup.send(view=view, file=square_file, ephemeral=False)
        else:
            await interaction.response.send_message(view=view, file=square_file)

class GameFieldSelect(discord.ui.Select):
    def __init__(
        self,
        items: list[str],
        placeholder: str,
        view_attr: str,
        default_value: str | None = None,
    ):
        self.view_attr = view_attr

        options = [
            discord.SelectOption(label=item, default=(item == default_value))
            for item in items[:25]
        ]

        super().__init__(placeholder=placeholder, options=options)

    async def callback(self, interaction: discord.Interaction):
        setattr(self.view, self.view_attr, self.values[0])
        await interaction.response.defer()


class CharacterSelect(GameFieldSelect):
    def __init__(self, game_data: dict, page: int = 0, default_char: str | None = None):
        all_chars = game_data.get("characters", [])
        start = page * 25
        page_chars = all_chars[start : start + 25]

        # Only show "(Page X/Y)" in the placeholder if there are more than 25 characters
        if len(all_chars) > 25:
            total_pages = (len(all_chars) - 1) // 25 + 1
            placeholder = f"Pick a Character (Page {page + 1}/{total_pages})..."
        else:
            placeholder = "Pick a Character..."

        super().__init__(
            items=page_chars,
            placeholder=placeholder,
            view_attr="selected_char",
            default_value=default_char,
        )


class CharTypeSelect(GameFieldSelect):
    def __init__(self, game_data: dict, default_type: str | None = None):
        super().__init__(
            items=game_data.get("char_type", []),
            placeholder="Pick a Type...",
            view_attr="selected_type",
            default_value=default_type,
        )

class SubmitButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Submit", style=discord.ButtonStyle.success)

    async def callback(self, interaction: discord.Interaction):
        char = self.view.selected_char
        char_type = self.view.selected_type
        game_data = self.view.game_data
        has_logo = self.view.has_logo

        if not char:
            await interaction.response.send_message(
                "Please make your selections before submitting.",
                ephemeral=True,
            )
            return

        # Acknowledge the button click immediately before scraping
        await interaction.response.defer()

        moves_data = await asyncio.to_thread(getMoveData, char, char_type, game_data)

        if moves_data:
            await interaction.edit_original_response(
                view=MoveMenuLayout(char, char_type, moves_data, game_data, has_logo)
            )
        else:
            await interaction.followup.send(
                ephemeral=True,
                content=(
                    f"Could not find any frame data for `{char}` "
                    f"If `{game_data['code']}` was an auto-scraped game, it's likely the format is not supported"
                )
            )

class WikiMenuLayout(discord.ui.LayoutView):
    def __init__(self, game_data: dict, has_logo: bool = False):
        super().__init__()

        self.selected_char = None
        self.selected_type = (
            game_data["char_type"][0] if game_data.get("char_type") else "Normal"
        )
        self.has_logo = has_logo
        self.game_data = game_data
        self.page = 0

        self.container = discord.ui.Container(accent_color=discord.Colour.blurple())
        self.add_item(self.container)

        self.rebuild()

    def rebuild(self):
        self.container.clear_items()

        title_text = discord.ui.TextDisplay(
            f"## {self.game_data['name']}\nSelect a character below."
        )

        if self.has_logo:
            header = discord.ui.Section(
                title_text,
                accessory=discord.ui.Thumbnail("attachment://square_logo.png"),
            )
            self.container.add_item(header)
        else:
            self.container.add_item(title_text)

        self.container.add_item(discord.ui.Separator())

        all_chars = self.game_data.get("characters", [])
        start = self.page * 25
        page_chars = all_chars[start : start + 25]

        if len(self.game_data.get("char_type", [])) > 1:
            row2 = discord.ui.ActionRow()
            row2.add_item(
                CharTypeSelect(
                    self.game_data,
                    default_type=self.selected_type,
                )
            )
            self.container.add_item(row2) 

        if page_chars:
            row1 = discord.ui.ActionRow()
            row1.add_item(
                CharacterSelect(
                    self.game_data,
                    page=self.page,
                    default_char=self.selected_char,
                )
            )
            self.container.add_item(row1)
        else:
            self.container.add_item(
                discord.ui.TextDisplay("*No characters found for this game.*")
            )

        if len(all_chars) > 25:
            max_page = (len(all_chars) - 1) // 25
            page_row = discord.ui.ActionRow()
            page_row.add_item(PageButton("◀ Prev 25", -1, disabled=(self.page == 0)))
            page_row.add_item(PageButton("Next 25 ▶", 1, disabled=(self.page >= max_page)))
            self.container.add_item(page_row)

        self.container.add_item(discord.ui.ActionRow(SubmitButton()))

class MoveSelect(discord.ui.Select):
    def __init__(self, moves_data: dict, page: int, default_move: str | None = None):
        all_inputs = list(moves_data.keys())
        filled_inputs = []
        for key in all_inputs:
            if len(moves_data[key]) > 3:
                filled_inputs.append(key)
        start = page * 25
        end = start + 25
        page_inputs = filled_inputs[start:end]

        options = [
            discord.SelectOption(
                label=move_input,
                value=move_input,
                default=(move_input == default_move),
            )
            for move_input in page_inputs
        ]
        total_pages = (len(filled_inputs) - 1) // 25 + 1
        super().__init__(
            placeholder=f"Select move (Page {page + 1}/{total_pages})...",
            options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        view: MoveMenuLayout = self.view
        view.selected_move = self.values[0]
        view.image = 0
        view.rebuild()
        await interaction.response.edit_message(view=view)

class PageButton(discord.ui.Button):
    def __init__(self, label, direction, disabled):
        super().__init__(label=label, style=discord.ButtonStyle.secondary, disabled=disabled)
        self.direction = direction

    async def callback(self, interaction: discord.Interaction):
        self.view.page += self.direction
        self.view.rebuild()
        await interaction.response.edit_message(view=self.view)

class ScrollButton(discord.ui.Button):
    def __init__(self, label, direction, disabled):
        super().__init__(label=label, style=discord.ButtonStyle.secondary, disabled=disabled)
        self.direction = direction

    async def callback(self, interaction: discord.Interaction):
        view: MoveMenuLayout = self.view
        view.image += self.direction
        view.rebuild()
        await interaction.response.edit_message(view=view)

class MoveMenuLayout(discord.ui.LayoutView):
    def __init__(self, char, char_type, moves_data, game_data, has_logo: bool = False):
        super().__init__()
        self.char = char
        self.char_type = char_type
        self.moves_data = moves_data
        self.game_data = game_data
        self.has_logo = has_logo
        self.page = 0
        self.image = 0
        self.selected_move = list(moves_data.keys())[0]
        self.container = discord.ui.Container(accent_color=discord.Colour.blue())
        self.add_item(self.container)

        self.rebuild()

    def rebuild(self):
        self.container.clear_items()
        move_data = self.moves_data[self.selected_move]

        select_row = discord.ui.ActionRow()
        select_row.add_item(
            MoveSelect(self.moves_data, self.page, default_move=self.selected_move)
        )
        self.container.add_item(select_row)

        if len(self.moves_data) > 25:
            max_page = (len(self.moves_data) - 1) // 25
            btn_row = discord.ui.ActionRow()
            btn_row.add_item(PageButton("◀ Prev 25", -1, disabled=(self.page == 0)))
            btn_row.add_item(PageButton("Next 25 ▶", 1, disabled=(self.page >= max_page)))
            self.container.add_item(btn_row)

        self.container.add_item(discord.ui.Separator())

        title_line = discord.ui.TextDisplay(
            f"# {self.char_type if self.char_type != 'Normal' else ''} {self.char}".strip()
        )
        move_line = discord.ui.TextDisplay(f"### {self.selected_move}")

        if self.has_logo:
            header = discord.ui.Section(
                title_line,
                move_line,
                accessory=discord.ui.Thumbnail("attachment://square_logo.png"),
            )
            self.container.add_item(header)
        else:
            self.container.add_item(title_line)
            self.container.add_item(move_line)

        image_urls = move_data.get("image_urls") or []
        if image_urls:
            hitbox_img = discord.ui.MediaGallery(
                discord.MediaGalleryItem(image_urls[self.image])
            )
            self.container.add_item(hitbox_img)

            max_images = len(image_urls)
            if max_images > 1:
                scroll_row = discord.ui.ActionRow()
                scroll_row.add_item(
                    ScrollButton("◀ Prev", -1, disabled=(self.image == 0))
                )
                scroll_row.add_item(
                    ScrollButton("Next ▶", 1, disabled=(self.image >= max_images - 1))
                )
                self.container.add_item(scroll_row)

        self.container.add_item(format_move_stats(move_data))

        base_wiki_url = "".join(self.game_data.get("wiki_url", []))

        if self.game_data["parser"] == "fat_json":
            footer_text = f"-# [Data from FAT Online](https://fullmeter.com/fatonline)"
        elif base_wiki_url and self.char:
            char_slug = self.char.replace(" ", "_")
            char_url = f"{base_wiki_url}/{char_slug}"
            footer_text = f"-# [{self.char} on Dustloop Wiki]({char_url})"
        elif base_wiki_url:
            footer_text = f"-# [Game Wiki Page]({base_wiki_url})"
        else:
            footer_text = "-# No wiki link available"

        self.container.add_item(
            discord.ui.Separator(spacing=discord.SeparatorSpacing.small)
        )
        self.container.add_item(discord.ui.TextDisplay(footer_text))

def make_square_thumbnail(image_url: str, game_code: str, size: int = 256) -> discord.File:
    """Loads a cached square PNG if it exists; otherwise downloads, pads, and caches it."""
    cache_dir = "./cache/img"
    os.makedirs(cache_dir, exist_ok=True)

    safe_code = "".join(c if c.isalnum() else "_" for c in game_code)
    cache_path = os.path.join(cache_dir, f"{safe_code}.png")

    if os.path.exists(cache_path):
        return discord.File(cache_path, filename="square_logo.png")

    resp = requests.get(image_url, timeout=10)
    resp.raise_for_status()

    img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
    img.thumbnail((size, size), Image.Resampling.LANCZOS)

    square_canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset_x = (size - img.width) // 2
    offset_y = (size - img.height) // 2
    square_canvas.paste(img, (offset_x, offset_y))

    square_canvas.save(cache_path, format="PNG")

    return discord.File(cache_path, filename="square_logo.png")

def clean_val(move_data: dict, key: str) -> str:
    val = move_data.get(key)
    if val is None or str(val).strip() == "":
        return "-"
    return str(val).strip()

def normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())

def format_move_stats(move_data: dict, max_width: int = 40) -> discord.ui.TextDisplay:
    norm_map = {}
    for raw_key, raw_val in move_data.items():
        if raw_key in ("Name", "name", "image", "image_urls"):
            continue
        val_str = "-" if raw_val is None or str(raw_val).strip() == "" else str(raw_val).strip()
        norm_map[normalize_key(raw_key)] = (raw_key, val_str)

    def pull_stat(display_label: str, *aliases: str) -> tuple[str, str]:
        for alias in aliases:
            n_key = normalize_key(alias)
            if n_key in norm_map:
                _, val = norm_map.pop(n_key)
                return (display_label, val)
        return (display_label, "-")

    row1 = [
        pull_stat("Startup", "startup"),
        pull_stat("Active", "active"),
        pull_stat("On-Block", "onblock", "blockadv", "frameadv"),
    ]
    row2 = [
        pull_stat("Damage", "damage", "dmg"),
        pull_stat("Guard", "guard", "guardlevel"),
        pull_stat("Recovery", "recovery"),
    ]

    long_sections = []
    for label, aliases in [
        ("Invuln", ("invuln", "invulnerability", "invul")),
        ("Cancel", ("cancel", "cancels")),
        ("Notes", ("notes", "description")),
    ]:
        _, val = pull_stat(label, *aliases)
        if val != "-":
            long_sections.append((label, val))

    extra_stats = [
        (orig_key, val)
        for orig_key, val in norm_map.values()
        if val != "-"
    ]

    def build_grid_row(pairs: list[tuple[str, str]]) -> str:
        widths = [max(len(h), len(str(v))) + 3 for h, v in pairs]
        headers = "".join(h.ljust(w) for (h, _), w in zip(pairs, widths)).rstrip()
        values = "".join(str(v).ljust(w) for (_, v), w in zip(pairs, widths)).rstrip()
        return f"{headers}\n{values}"

    blocks = [build_grid_row(row1), build_grid_row(row2)]

    for i in range(0, len(extra_stats), 3):
        chunk = extra_stats[i : i + 3]
        blocks.append(build_grid_row(chunk))

    for label, val in long_sections:
        wrapped_text = textwrap.fill(val, width=max_width)
        blocks.append(f"{label}\n{wrapped_text}")

    return discord.ui.TextDisplay("```\n" + "\n\n".join(blocks) + "\n```")

async def setup(client):
    await client.add_cog(Wiki(client), guild=TEST_GUILD)
