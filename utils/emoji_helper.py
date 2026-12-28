import io
import re
from pathlib import Path
import requests
from PIL import Image
import discord

ROOT_DIR = Path(__file__).resolve().parent.parent
LOGO_CACHE_DIR = ROOT_DIR / "cache" / "game_logos"

def fetch_icon_bytes(url: str) -> bytes | None:
    try:
        resp = requests.get(url, headers={"User-Agent": "ReplayDiscBot/1.0"}, timeout=10)
        content_type = resp.headers.get("Content-Type", "").lower()
        if resp.status_code == 200 and content_type.startswith("image/"):
            return resp.content
    except requests.RequestException:
        pass
    return None

def make_emoji_key(game_code: str, char_name: str) -> str:
    base_char = re.sub(r"^[chf]-", "", char_name.strip(), flags=re.IGNORECASE)
    clean = re.sub(r"[^a-zA-Z0-9_]", "_", f"{game_code}_{base_char}")
    clean = re.sub(r"_+", "_", clean).strip("_")[:32]
    return clean.lower() if len(clean) >= 2 else f"char_{clean.lower()}"

async def get_or_create_app_emoji(
    bot: discord.Client,
    app_emojis: dict[str, str],
    raw_name: str,
    image_bytes: bytes,
) -> str | None:
    """Returns '<:name:id>' from cache, or resizes and uploads a new Application Emoji dynamically."""
    clean_name = re.sub(r"[^a-zA-Z0-9_]", "_", raw_name)
    clean_name = re.sub(r"_+", "_", clean_name).strip("_")[:32]
    if len(clean_name) < 2:
        clean_name = f"icon_{clean_name}"

    key = clean_name.lower()
    if key in app_emojis:
        return app_emojis[key]

    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        img.thumbnail((128, 128), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
    except Exception as e:
        print(f"Skipping invalid image for emoji '{clean_name}': {e}")
        return None

    try:
        new_emoji = await bot.create_application_emoji(
            name=clean_name,
            image=buf.getvalue(),
        )
        emoji_str = str(new_emoji)
        app_emojis[key] = emoji_str
        return emoji_str
    except discord.HTTPException as e:
        print(f"Failed to upload application emoji '{clean_name}': {e}")
        return None

def get_squared_game_logo(game_code: str, logo_url: str, size: int = 128) -> discord.File | None:
    """Downloads a game logo, pads it onto a transparent 1:1 square canvas, caches it, and returns a discord.File."""
    LOGO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_code = "".join(c if c.isalnum() else "_" for c in game_code.lower())
    cache_path = LOGO_CACHE_DIR / f"{safe_code}.png"

    if cache_path.exists():
        return discord.File(cache_path, filename="game_logo.png")

    try:
        resp = requests.get(logo_url, headers={"User-Agent": "ReplayDiscBot/1.0"}, timeout=10)
        if resp.status_code != 200:
            return None

        img = Image.open(io.BytesIO(resp.content)).convert("RGBA")

        # Trim transparent outer margins so the logo fills the square nicely
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)

        # Resize proportionally so the longest side fits inside `size` (with a small 8px margin)
        inner_size = size - 8
        img.thumbnail((inner_size, inner_size), Image.Resampling.LANCZOS)

        # Center onto a transparent 1:1 square canvas
        square_canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        offset_x = (size - img.width) // 2
        offset_y = (size - img.height) // 2
        square_canvas.paste(img, (offset_x, offset_y), img)

        square_canvas.save(cache_path, format="PNG")
        return discord.File(cache_path, filename="game_logo.png")
    except Exception:
        return None