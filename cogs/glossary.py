import discord
import asyncio
import difflib
from urllib.parse import quote
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
from scrapers.infil_scraper import format_infil_text, load_infil_glossary
import os

load_dotenv()
token = os.getenv('DISCORD_TOKEN')
TEST_GUILD = discord.Object(id=int(os.getenv('TEST_GUILD_ID')))

class Glossary(commands.Cog):
    def __init__(self, client):
        self.client = client
        self.load_glossary_data()

    def load_glossary_data(self):
      entries = load_infil_glossary()
      self.glossary_by_term = {}
      self.glossary_search_pool = {}  # maps lowercase term/alias -> canonical term name

      for item in entries:
        canonical = item["term"]
        self.glossary_by_term[canonical.lower()] = item
        self.glossary_search_pool[canonical.lower()] = canonical

        for alias in item.get("altterm") or []:
          self.glossary_search_pool[alias.lower()] = canonical

    async def glossary_autocomplete(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
      if not current.strip():
        return [
            app_commands.Choice(name=item["term"], value=item["term"])
            for item in list(self.glossary_by_term.values())[:25]
        ]

      query = current.lower().strip()
      matched_terms = []

      # 1. Exact/substring matches on canonical terms first, then aliases (e.g. "oki" -> "Okizeme (Oki)")
      for key_lower, canonical in self.glossary_search_pool.items():
        if query in key_lower and canonical not in matched_terms:
          matched_terms.append(canonical)

      # 2. Fuzzy typo matches
      for hit in difflib.get_close_matches(
          query, self.glossary_search_pool.keys(), n=25, cutoff=0.55
      ):
        canonical = self.glossary_search_pool[hit]
        if canonical not in matched_terms:
          matched_terms.append(canonical)

      choices = []
      for canonical in matched_terms[:25]:
        entry = self.glossary_by_term[canonical.lower()]
        # If the user searched an alias (like "DP"), show "Dragon Punch (DP)" in the dropdown
        matching_alias = next(
            (a for a in (entry.get("altterm") or []) if query in a.lower()),
            None,
        )
        label = (
            f"{canonical} ({matching_alias})"
            if matching_alias and query not in canonical.lower()
            else canonical
        )
        choices.append(app_commands.Choice(name=label[:100], value=canonical))

      return choices

    group = app_commands.Group(name="glossary", description="commands for retrieving information from the fighting game glossary")

    @group.command(name="search", description="Searches fighting game glossary to find definition of fighting game term")
    @app_commands.describe(term="Type a term or abbreviation (e.g., Okizeme, DP, Shimmy, Roman Cancel)")
    @app_commands.autocomplete(term=glossary_autocomplete)
    async def glossary(self, interaction: discord.Interaction, term: str):
      # Match either canonical term or direct alias input (e.g. user typed "oki" and hit Enter)
      canonical = self.glossary_search_pool.get(term.lower().strip(), term)
      entry = self.glossary_by_term.get(canonical.lower())

      if not entry:
        await interaction.response.send_message(
            f"Could not find a glossary entry for `{term}`.", ephemeral=True
        )
        return

      await interaction.response.send_message(view=GlossaryLayout(entry, app_emojis=self.client.app_emojis))

class GlossaryLayout(discord.ui.LayoutView):
    def __init__(self, entry: dict, app_emojis: dict[str, str] | None = None):
        super().__init__()
        container = discord.ui.Container(accent_color=discord.Colour.gold())

        term_name = entry["term"]
        glossary_url = f"https://glossary.infil.net/{quote(term_name)}"

        # Match each game tag (e.g., ["COM", "SF"]) to its Application Emoji
        app_emojis = app_emojis or {}
        game_tags = entry.get("games") or []
        matched_emojis = [
            app_emojis[tag.lower()]
            for tag in game_tags
            if tag.lower() in app_emojis
        ]

        # Append emojis next to the title (e.g., "## Fireball <:COM:12345>")
        emoji_suffix = f" {' '.join(matched_emojis)}" if matched_emojis else ""
        container.add_item(discord.ui.TextDisplay(f"## {term_name}{emoji_suffix}"))

        # Aliases (if present)
        alt_terms = entry.get("altterm") or []
        if alt_terms:
            container.add_item(
                discord.ui.TextDisplay(f"-# **Also known as:** {', '.join(alt_terms)}")
            )

        container.add_item(discord.ui.Separator())

        # Definition
        clean_def = format_infil_text(entry.get("def", ""), link_terms=True)
        if len(clean_def) > 3500:
            clean_def = clean_def[:3497] + "..."
        container.add_item(discord.ui.TextDisplay(clean_def))

        # 4. Direct .mp4 Video OR Image/GIF + Caption
        media_url = None
        media_caption = None
        caption_prefix = ""

        if entry.get("video"):
            video_info = entry["video"]
            media_url = f"https://glossary.infil.net/videos/{quote(term_name)}.mp4"
            media_caption = video_info[1] if len(video_info) > 1 else None
            caption_prefix = "Video"
        elif entry.get("image"):
            image_info = entry["image"]
            ext = image_info[0].lstrip(".")
            media_url = f"https://glossary.infil.net/images/terms/{quote(term_name)}.{ext}"
            media_caption = image_info[1] if len(image_info) > 1 else None
            caption_prefix = "Image"

        if media_url:
            # Clean any Infil markup (!<'...'> or <a href=...>) inside the caption too
            clean_caption = format_infil_text(media_caption, link_terms=False) if media_caption else None

            container.add_item(
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(
                        media=media_url,
                        description=clean_caption[:1024] if clean_caption else None,
                    )
                )
            )
            if clean_caption:
                container.add_item(discord.ui.TextDisplay(f"-# *{caption_prefix}:* {clean_caption}"))

        # Japanese translation (if present)
        if entry.get("jp"):
            clean_jp = format_infil_text(entry["jp"], link_terms=True)
            container.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.small))
            container.add_item(discord.ui.TextDisplay(f"**Japanese:**\n{clean_jp}"))

        # Footer link
        container.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(
            discord.ui.TextDisplay(
                f"-# [View full entry on Infil's Glossary]({glossary_url})"
            )
        )

        self.add_item(container)

async def setup(client):
    await client.add_cog(Glossary(client), guild=TEST_GUILD)