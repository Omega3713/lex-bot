from urllib.parse import quote
from constants import REPLAY_THEATER_GAMES
import requests
import time
import re
from utils.replay_helpers import parse_team_query, team_matches

API_BASE_URL = "https://replaytheater.app/api"
ICON_BASE_URL = "https://replaytheater.app/character_icons"

# Cache key now includes the filter tuple so each character/matchup search is cached separately
_MATCH_CACHE: dict[tuple, tuple[float, dict]] = {}
CACHE_TTL_SECONDS = 600  # 10 minutes

def build_rt_icon_url(game_code: str, char_name: str | None) -> str | None:
    if not char_name:
        return None
    # Remove characters forbidden in URLs/filenames (like '?' in 'Bedman?'), keeping '-', "'", '()', and spaces
    clean_filename = re.sub(r'[?:\\/*<>|"]', "", char_name).strip()
    encoded_name = quote(clean_filename, safe="()'")
    return f"{ICON_BASE_URL}/{game_code.lower()}/{encoded_name}.png"
                                                        
def fetch_replay_theater_page(
    game_code: str,
    page: int = 1,
    limit: int = 100,
    character: str | None = None,
    character2: str | None = None,
    player: str | None = None,
    player2: str | None = None,
) -> dict:
    # Send only the primary (first) character in a team query to Replay Theater's c1/c2 API params
    c1_list = parse_team_query(character)
    c2_list = parse_team_query(character2)
    c1 = c1_list[0] if c1_list else ""
    c2 = c2_list[0] if c2_list else ""

    p1 = player.strip() if player else ""
    p2 = player2.strip() if player2 else ""

    if not c1 and c2:
        c1, c2 = c2, ""
    if not p1 and p2:
        p1, p2 = p2, ""

    cache_key = (game_code.lower(), page, limit, c1.lower(), c2.lower(), p1.lower(), p2.lower())
    now = time.time()

    if cache_key in _MATCH_CACHE:
        cached_time, cached_data = _MATCH_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    params = {
        "game": game_code.lower(),
        "page": page,
        "limit": limit,
    }
    if c1:
        params["c1"] = c1
    if c2:
        params["c2"] = c2
    if p1:
        params["p1"] = p1
    if p2:
        params["p2"] = p2

    resp = requests.get(
        f"{API_BASE_URL}/matches",
        params=params,
        headers={"User-Agent": "ReplayDiscBot/1.0"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()

    _MATCH_CACHE[cache_key] = (now, data)
    return data


def normalize_rt_match(raw: dict, game_code: str) -> dict:
    """Normalizes a Replay Theater match object into a standard schema across all databases."""
    p1_chars = [
        raw[k] for k in ("p1_char", "p1_char2", "p1_char3", "p1_char4") if raw.get(k)
    ]
    p2_chars = [
        raw[k] for k in ("p2_char", "p2_char2", "p2_char3", "p2_char4") if raw.get(k)
    ]

    p1_icons = [build_rt_icon_url(game_code, c) for c in p1_chars]
    p2_icons = [build_rt_icon_url(game_code, c) for c in p2_chars]
    return {
        "id": raw.get("id"),
        "game_code": game_code.lower(),
        "game_name": raw.get("game", game_code.upper()),
        "p1_name": raw.get("p1_name") or "Unknown",
        "p1_chars": p1_chars,
        "p2_name": raw.get("p2_name") or "Unknown",
        "p2_chars": p2_chars,
        "video_link": raw.get("video_link") or "",
        "upload_date": raw.get("upload_date") or "",
        "tag": raw.get("tag") or "",
        "p1_icon_url": p1_icons[0] if p1_icons else None,
        "p2_icon_url": p2_icons[0] if p2_icons else None,
        "p1_icon_urls": p1_icons,
        "p2_icon_urls": p2_icons,
    }


def search_replay_theater_matches(
    game_code: str,
    character: str | None = None,
    character2: str | None = None,
    player: str | None = None,
    player2: str | None = None,
    max_results: int = 150,
) -> list[dict]:
    results = []
    seen_ids = set()
    page = 1
    limit = 100

    c1_parts = parse_team_query(character)
    c2_parts = parse_team_query(character2)
    p1_q = player.lower().strip() if player else ""
    p2_q = player2.lower().strip() if player2 else ""

    while True:
        payload = fetch_replay_theater_page(
            game_code,
            page=page,
            limit=limit,
            character=c1_parts[0] if c1_parts else None,
            character2=c2_parts[0] if c2_parts else None,
            player=player,
            player2=player2,
        )
        raw_matches = payload.get("matches") or []
        if not raw_matches:
            break

        for raw in raw_matches:
            match_id = raw.get("id")
            if match_id in seen_ids:
                continue
            seen_ids.add(match_id)

            match = normalize_rt_match(raw, game_code)

            # 1. Player & Player 2 filter (matches either side)
            p1_lower = match["p1_name"].lower()
            p2_lower = match["p2_name"].lower()

            if p1_q:
                in_p1 = p1_q in p1_lower
                in_p2 = p1_q in p2_lower
                if not (in_p1 or in_p2):
                    continue
                if p2_q:
                    vs_ok = (in_p1 and p2_q in p2_lower) or (in_p2 and p2_q in p1_lower)
                    if not vs_ok:
                        continue
            elif p2_q:
                if not (p2_q in p1_lower or p2_q in p2_lower):
                    continue

            # 2. Character & Character 2 filter
            all_p1 = [c.lower() for c in match["p1_chars"]]
            all_p2 = [c.lower() for c in match["p2_chars"]]

            if c1_parts:
                in_p1 = team_matches(c1_parts, all_p1)
                in_p2 = team_matches(c1_parts, all_p2)
                if not (in_p1 or in_p2):
                    continue
                if c2_parts:
                    vs_ok = (in_p1 and team_matches(c2_parts, all_p2)) or (
                        in_p2 and team_matches(c2_parts, all_p1)
                    )
                    if not vs_ok:
                        continue
            elif c2_parts:
                if not (team_matches(c2_parts, all_p1) or team_matches(c2_parts, all_p2)):
                    continue

            results.append(match)
            if len(results) >= max_results:
                return results

        total_count = int(payload.get("total_count") or 0)
        if page * limit >= total_count or len(results) >= max_results:
            break
        page += 1

    return results


def get_rt_autocomplete_options(game_code: str) -> tuple[list[str], list[str]]:
    """Extracts sorted unique characters and players from recent matches for Discord autocomplete."""
    payload = fetch_replay_theater_page(game_code, page=1, limit=50)
    chars = set()
    players = set()

    for raw in payload.get("matches") or []:
        for k in ("p1_char", "p1_char2", "p1_char3", "p1_char4", "p2_char", "p2_char2", "p2_char3", "p2_char4"):
            if raw.get(k):
                chars.add(raw[k])
        if raw.get("p1_name"):
            players.add(raw["p1_name"])
        if raw.get("p2_name"):
            players.add(raw["p2_name"])

    return sorted(chars), sorted(players)