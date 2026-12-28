import asyncio
import os
import re
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from constants import REPLAY_GAMES
from scrapers.melty_games import (
    get_melty_autocomplete_options,
    search_melty_matches,
)
from scrapers.replay_theater import (
    get_rt_autocomplete_options,
    search_replay_theater_matches,
)
from scrapers.boost import (
    get_boost_autocomplete_options,
    search_boost_matches,
)
from scrapers.slowtrainroll import (
    get_str_autocomplete_options,
    search_str_matches,
)
from utils.emoji_helper import (
    fetch_icon_bytes,
    get_or_create_app_emoji,
    get_squared_game_logo,
    make_emoji_key,
)

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

async def populate_page_emojis(client: discord.Client, page_matches: list[dict]):
    """Downloads and uploads any missing character/assist emojis for the active page."""
    for m in page_matches:
        for chars_key, icons_key, single_key in (
            ("p1_chars", "p1_icon_urls", "p1_icon_url"),
            ("p2_chars", "p2_icon_urls", "p2_icon_url"),
        ):
            chars = m.get(chars_key) or []
            icon_urls = m.get(icons_key) or ([m[single_key]] if m.get(single_key) else [])

            for idx, (char_name, icon_url) in enumerate(zip(chars, icon_urls)):
                if not char_name or not icon_url:
                    continue
                # Distinguish assist emoji keys (e.g. 'dfci_miyuki_assist' vs 'dfci_miyuki')
                suffix = "_assist" if (m["game_code"] in {"dfc", "dfci"} and idx == 1) else ""
                emoji_key = make_emoji_key(m["game_code"], f"{char_name}{suffix}")

                if emoji_key not in client.app_emojis:
                    img_bytes = await asyncio.to_thread(fetch_icon_bytes, icon_url)
                    if img_bytes:
                        await get_or_create_app_emoji(
                            client, client.app_emojis, emoji_key, img_bytes
                        )

class Replay(commands.Cog):
    def __init__(self, client):
        self.client = client

    async def cog_load(self):
        """Pre-warms Boost JSON caches in the background so autocomplete responds instantly (<1ms)."""
        for code in ("dfci", "maab"):
            cfg = REPLAY_GAMES.get(code)
            if cfg:
                asyncio.create_task(
                    asyncio.to_thread(
                        get_boost_autocomplete_options,
                        cfg["base_url"],
                        endpoint=cfg.get("endpoint", "/api/getAllVideos"),
                        version=cfg.get("version"),
                    )
                )

    async def _get_source_autocomplete_data(self, game_cfg: dict) -> tuple[list[str], list[str]]:
        """Routes character & player list retrieval based on the game's replay source."""
        source = game_cfg.get("source")
        if source == "replay_theater":
            return await asyncio.to_thread(
                get_rt_autocomplete_options, game_cfg["api_code"]
            )
        if source == "melty_games":
            return await asyncio.to_thread(
                get_melty_autocomplete_options, game_cfg["base_url"]
            )
        if source == "boost":
            return await asyncio.to_thread(
                get_boost_autocomplete_options,
                game_cfg["base_url"],
                endpoint=game_cfg.get("endpoint", "/api/getAllVideos"),
                version=game_cfg.get("version"),
            )
        if source == "slowtrainroll":
            return await asyncio.to_thread(
                get_str_autocomplete_options, game_cfg["base_url"]
            )
        return [], []

    async def game_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        query = current.lower().strip()
        choices = []
        for code, info in REPLAY_GAMES.items():
            label = f"{info['name']} ({code.upper()})"
            if not query or query in label.lower() or query in code:
                choices.append(app_commands.Choice(name=label[:100], value=code))
        return choices[:25]

    async def character_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        selected_game = getattr(interaction.namespace, "game", None)
        if not selected_game:
            return []

        game_cfg = REPLAY_GAMES.get(selected_game.lower())
        if not game_cfg:
            return []

        try:
            chars, _ = await self._get_source_autocomplete_data(game_cfg)
        except Exception:
            return []

        # Support multi-character / assist entry separated by ',' or '/' (e.g., "Tomoka, Dok")
        prefix_str = ""
        search_term = current
        if "," in current or "/" in current:
            match = re.match(r"^(.*[,/]\s*)(.*)$", current)
            if match:
                prefix_str, search_term = match.group(1), match.group(2)

        query = search_term.lower().strip()
        already_picked = {p.strip().lower() for p in re.split(r"[,/]", prefix_str) if p.strip()}

        # Exclude characters already typed before the comma
        available = [c for c in chars if c.lower() not in already_picked]

        if not query:
            matches = available[:25]
        else:
            starts = [c for c in available if c.lower().startswith(query)]
            contains = [c for c in available if query in c.lower() and c not in starts]
            matches = (starts + contains)[:25]

        return [
            app_commands.Choice(name=f"{prefix_str}{c}"[:100], value=f"{prefix_str}{c}"[:100])
            for c in matches
        ]

    async def player_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        selected_game = getattr(interaction.namespace, "game", None)
        if not selected_game:
            return []

        game_cfg = REPLAY_GAMES.get(selected_game.lower())
        if not game_cfg:
            return []

        try:
            _, players = await self._get_source_autocomplete_data(game_cfg)
        except Exception:
            return []

        query = current.lower().strip()
        if not query:
            return [app_commands.Choice(name=p, value=p) for p in players[:25]]

        prefix = [p for p in players if p.lower().startswith(query)]
        substr = [p for p in players if query in p.lower() and p not in prefix]
        return [app_commands.Choice(name=p, value=p) for p in (prefix + substr)[:25]]

    group = app_commands.Group(
        name="replay",
        description="commands for retrieving information from relevant fighting game replay databases",
    )

    @group.command(name="search", description="Search tournament and casual match VODs")
    @app_commands.describe(
        game="Select a fighting game",
        character="Filter by character (For teams or assists, separate you characters with / or ,)",
        opponent="Optional opposing character for matchup VODs (For teams or assists, separate you characters with / or ,)",
        player="Optional player 1 tag",
        player2="Optional player 2 tag for head-to-head VODs",
    )
    @app_commands.autocomplete(
        game=game_autocomplete,
        character=character_autocomplete,
        opponent=character_autocomplete,
        player=player_autocomplete,
        player2=player_autocomplete,
    )
    async def replays(
        self,
        interaction: discord.Interaction,
        game: str,
        character: str | None = None,
        opponent: str | None = None,
        player: str | None = None,
        player2: str | None = None,
    ):
        game_cfg = REPLAY_GAMES.get(game.lower())
        if not game_cfg:
            await interaction.response.send_message(
                f"Unknown game code `{game}`.", ephemeral=True
            )
            return

        await interaction.response.defer()

        source = game_cfg.get("source")
        if source == "replay_theater":
            matches = await asyncio.to_thread(
                search_replay_theater_matches,
                game_cfg["api_code"],
                character=character,
                character2=opponent,
                player=player,
                player2=player2,
            )
        elif source == "melty_games":
            matches = await asyncio.to_thread(
                search_melty_matches,
                game_cfg["api_code"],
                game_cfg["base_url"],
                character=character,
                character2=opponent,
                player=player,
                player2=player2,
            )
        elif source == "boost":
            matches = await asyncio.to_thread(
                search_boost_matches,
                game_cfg["api_code"],
                game_cfg["name"],
                game_cfg["base_url"],
                endpoint=game_cfg.get("endpoint", "/api/getAllVideos"),
                version=game_cfg.get("version"),
                character=character,
                character2=opponent,
                player=player,
                player2=player2,
            )
        elif source == "slowtrainroll":
            matches = await asyncio.to_thread(
                search_str_matches,
                game_cfg["api_code"],
                game_cfg["base_url"],
                character=character,
                character2=opponent,
                player=player,
                player2=player2,
            )
        else:
            await interaction.edit_original_response(
                content=f"Replay fetcher for `{source}` is not implemented yet."
            )
            return

        if not matches:
            await interaction.edit_original_response(
                content=f"No replays found for **{game_cfg['name']}** with those filters."
            )
            return

        filters = []
        if character and opponent:
            filters.append(f"{character} vs {opponent}")
        elif character:
            filters.append(f"Character: {character}")
        if player and player2:
            filters.append(f"{player} vs {player2}")
        elif player or player2:
            filters.append(f"Player: {player or player2}")

        await populate_page_emojis(self.client, matches[:MATCHES_PER_PAGE])

        logo_url = game_cfg.get("icon_url") or f"https://replaytheater.app{game_cfg['api_code']}.png"
        logo_file = await asyncio.to_thread(get_squared_game_logo, game_cfg["api_code"], logo_url)

        view = ReplayLayout(
            game_name=game_cfg["name"],
            game_code=game_cfg["api_code"],
            matches=matches,
            filter_summary=" • ".join(filters),
            app_emojis=self.client.app_emojis,
            has_logo=bool(logo_file),
        )

        if logo_file:
            await interaction.edit_original_response(view=view, attachments=[logo_file])
        else:
            await interaction.edit_original_response(view=view)

MATCHES_PER_PAGE = 8

class ReplaySelect(discord.ui.Select):
    def __init__(self, page_matches: list[dict], page_offset: int):
        options = []
        for idx, m in enumerate(page_matches):
            global_idx = page_offset + idx
            p1_team = " / ".join(m["p1_chars"]) or "?"
            p2_team = " / ".join(m["p2_chars"]) or "?"

            label = f"{idx + 1}. {m['p1_name']} vs {m['p2_name']}"[:100]
            desc = f"{p1_team} vs {p2_team}"
            if m.get("tag"):
                desc = f"{desc} • {m['tag']}"

            options.append(
                discord.SelectOption(
                    label=label,
                    value=str(global_idx),
                    description=desc[:100],
                )
            )

        super().__init__(
            placeholder="Select a replay to watch VOD...",
            options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        view: ReplayLayout = self.view
        view.selected_match_idx = int(self.values[0])
        view.rebuild()
        await interaction.response.edit_message(view=view)

        if view.video_message:
            try:
                await view.video_message.delete()
            except discord.HTTPException:
                pass
            view.video_message = None

        selected_match = view.matches[view.selected_match_idx]
        video_link = selected_match.get("video_link")
        if video_link:
            view.video_message = await interaction.followup.send(
                content=video_link,
                wait=True,
            )


class BackToReplaysButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="◀ Back to Replays", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        view: ReplayLayout = self.view
        view.selected_match_idx = None
        view.rebuild()
        await interaction.response.edit_message(view=view)

        # Delete the follow-up YouTube video message to keep the channel clean
        if view.video_message:
            try:
                await view.video_message.delete()
            except discord.HTTPException:
                pass
            view.video_message = None


class ReplayPageButton(discord.ui.Button):
    def __init__(self, label: str, direction: int, disabled: bool):
        super().__init__(
            label=label, style=discord.ButtonStyle.secondary, disabled=disabled
        )
        self.direction = direction

    async def callback(self, interaction: discord.Interaction):
        view: ReplayLayout = self.view
        view.page += self.direction

        await interaction.response.defer()
        start = view.page * MATCHES_PER_PAGE
        await populate_page_emojis(
            interaction.client, view.matches[start : start + MATCHES_PER_PAGE]
        )

        view.rebuild()
        await interaction.edit_original_response(view=view)


class ReplayLayout(discord.ui.LayoutView):
    def __init__(
        self,
        game_name: str,
        game_code: str,
        matches: list[dict],
        filter_summary: str = "",
        app_emojis: dict[str, str] | None = None,
        has_logo: bool = False,
    ):
        super().__init__()
        self.game_name = game_name
        self.game_code = game_code.lower()
        self.matches = matches
        self.filter_summary = filter_summary
        self.app_emojis = app_emojis or {}
        self.has_logo = has_logo
        self.page = 0
        self.selected_match_idx: int | None = None
        self.video_message: discord.WebhookMessage | None = None  # Tracks active VOD message

        self.container = discord.ui.Container(accent_color=discord.Colour.red())
        self.add_item(self.container)

        self.rebuild()

    def _format_player_side(self, player_name: str, chars: list[str]) -> str:
        if not chars:
            return f"**{player_name}** (Unknown)"

        # Pair each character/assist name with its inline emoji if available
        formatted_members = []
        for idx, char_name in enumerate(chars):
            suffix = "_assist" if (self.game_code in {"dfc", "dfci"} and idx == 1) else ""
            key = make_emoji_key(self.game_code, f"{char_name}{suffix}")
            emoji = self.app_emojis.get(key, "")
            formatted_members.append(f"{emoji} {char_name}".strip())

        return f"**{player_name}** ({' / '.join(formatted_members)})"

    def rebuild(self):
        self.container.clear_items()

        # =========================================================
        # MODE A: SINGLE REPLAY DETAIL VIEW (When a match is picked)
        # =========================================================
        if self.selected_match_idx is not None and 0 <= self.selected_match_idx < len(self.matches):
            m = self.matches[self.selected_match_idx]
            p1_str = self._format_player_side(m["p1_name"], m["p1_chars"])
            p2_str = self._format_player_side(m["p2_name"], m["p2_chars"])

            meta_parts = [self.game_name]
            if m.get("tag"):
                meta_parts.append(m["tag"])
            if m.get("upload_date"):
                meta_parts.append(m["upload_date"])

            header_text = discord.ui.TextDisplay(
                f"## {p1_str} vs {p2_str}\n-# {' • '.join(meta_parts)}"
            )

            if self.has_logo:
                self.container.add_item(
                    discord.ui.Section(
                        header_text,
                        accessory=discord.ui.Thumbnail("attachment://game_logo.png"),
                    )
                )
            else:
                self.container.add_item(header_text)

            self.container.add_item(discord.ui.Separator())

            # Back button to return to the paginated replay list (plus direct link button)
            nav_row = discord.ui.ActionRow()
            nav_row.add_item(BackToReplaysButton())
            if m.get("video_link"):
                nav_row.add_item(
                    discord.ui.Button(label="Watch on YouTube", url=m["video_link"])
                )
            self.container.add_item(nav_row)
            return

        # =========================================================
        # MODE B: PAGINATED REPLAY LIST VIEW
        # =========================================================
        total_matches = len(self.matches)
        total_pages = max(1, (total_matches - 1) // MATCHES_PER_PAGE + 1)

        subtitle = f"-# {self.filter_summary} • " if self.filter_summary else "-# "
        subtitle += f"Showing {total_matches} match{'es' if total_matches != 1 else ''} (Page {self.page + 1}/{total_pages})"
        title_block = discord.ui.TextDisplay(f"## {self.game_name} Replays\n{subtitle}")

        if self.has_logo:
            self.container.add_item(
                discord.ui.Section(
                    title_block,
                    accessory=discord.ui.Thumbnail("attachment://game_logo.png"),
                )
            )
        else:
            self.container.add_item(title_block)

        self.container.add_item(discord.ui.Separator())

        start = self.page * MATCHES_PER_PAGE
        page_matches = self.matches[start : start + MATCHES_PER_PAGE]

        match_lines = []
        for idx, m in enumerate(page_matches):
            p1_str = self._format_player_side(m["p1_name"], m["p1_chars"])
            p2_str = self._format_player_side(m["p2_name"], m["p2_chars"])

            meta_parts = []
            if m.get("tag"):
                meta_parts.append(m["tag"])
            if m.get("upload_date"):
                meta_parts.append(m["upload_date"])

            meta_line = f"-# {' • '.join(meta_parts)}" if meta_parts else ""
            match_lines.append(f"**{idx + 1}.** {p1_str} vs {p2_str}\n{meta_line}".strip())

        self.container.add_item(discord.ui.TextDisplay("\n\n".join(match_lines)))

        # Dropdown to select any of the 8 matches on the current page
        if page_matches:
            select_row = discord.ui.ActionRow()
            select_row.add_item(ReplaySelect(page_matches, start))
            self.container.add_item(select_row)

        # Pagination buttons
        if total_matches > MATCHES_PER_PAGE:
            nav_row = discord.ui.ActionRow()
            nav_row.add_item(ReplayPageButton("◀ Prev", -1, disabled=(self.page == 0)))
            nav_row.add_item(
                ReplayPageButton("Next ▶", 1, disabled=(self.page >= total_pages - 1))
            )
            self.container.add_item(nav_row)

async def setup(client):
    await client.add_cog(Replay(client), guild=TEST_GUILD)