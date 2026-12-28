from parsers.tools.sc_tools import *
import os
import json
from constants import FAT_JSON_URLS, FAT_KEY_MAP

def load_fat_game_json(game_code: str) -> dict:
    """Downloads and locally caches the FAT JSON file for a supported game."""
    url = FAT_JSON_URLS.get(game_code.upper())
    if not url:
        return {}

    os.makedirs("./cache/fat", exist_ok=True)
    safe_code = "".join(c if c.isalnum() else "_" for c in game_code.upper())
    cache_path = f"./cache/fat/{safe_code}.json"

    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    return data

def parse_fat_json(char: str, game_data: dict) -> dict:
    """Converts FAT JSON character move data into the bot's standard moves_data format."""
    all_chars_data = load_fat_game_json(game_data["code"])
    if not all_chars_data:
        return {}

    # Case-insensitive character lookup (e.g. "Ryu" or "Chun-Li")
    char_obj = all_chars_data.get(char)
    if not char_obj:
        for key, val in all_chars_data.items():
            if key.lower() == char.lower():
                char_obj = val
                break

    if not char_obj or "moves" not in char_obj:
        return {}

    # Merge "normal" and all variant/install sub-dictionaries into one flat dictionary
    merged_raw_moves = {}
    for category_moves in char_obj["moves"].values():
        if isinstance(category_moves, dict):
            merged_raw_moves.update(category_moves)

    moves_data = {}
    image_map = scrape_supercombo_images(char, game_data)

    for move_name, raw_stats in merged_raw_moves.items():
        if not isinstance(raw_stats, dict):
            continue

        # Prefer numPad notation (e.g., "5LP", "236P") as the dictionary key; fallback to move_name
        move_input = (
            raw_stats.get("numCmd")
            or raw_stats.get("plnCmd")
            or move_name
        )

        # Avoid overwriting if two moves share a notation (append move_name to disambiguate)
        if move_input in moves_data:
            move_input = f"{move_input} ({move_name})"

        formatted_entry = {
            "Name": raw_stats.get("cmnName") or raw_stats.get("moveName") or move_name,
            "image_urls": [],  # FAT JSON does not host hitbox images
        }

        for fat_key, display_key in FAT_KEY_MAP.items():
            val = raw_stats.get(fat_key)
            if val is None or val == "":
                continue

            # FAT stores xx and extraInfo as lists
            if isinstance(val, list):
                val = ", ".join(str(x) for x in val if x)

            formatted_entry[display_key] = str(val)

        moves_data[move_input] = formatted_entry

        move_name = moves_data[move_input]["Alt. Name"] if moves_data[move_input]["Alt. Name"] else moves_data[move_input]["Name"]
        moves_data[move_input]["image_urls"] = find_sprites_for_move(move_name, move_input, image_map)
            
    return moves_data