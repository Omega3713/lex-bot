import re
import time
from urllib.parse import quote
import requests
from utils.replay_helpers import parse_team_query, team_matches

# Cache the full video payload per base_url
_BOOST_CACHE: dict[str, tuple[float, list[dict]]] = {}
CACHE_TTL_SECONDS = 900  # 15 minutes

DFCI_CHAR_SLUGS = {
    "akira": "yak",
    "ako": "ako",
    "asuna": "asu",
    "emi": "emi",
    "kirino": "krn",
    "kirito": "krt",
    "kuroko": "krk",
    "kuroyukihime": "kur",
    "mikoto": "mik",
    "miyuki": "sbm",
    "quenser": "qen",
    "qwenthur": "qen",
    "rentaro": "stm",
    "selvaria": "slv",
    "shana": "sha",
    "shizuo": "hiw",
    "taiga": "tgr",
    "tatsuya": "oni",
    "tomoka": "tmk",
    "yukina": "ykn",
    "yuuki": "yuk",
}

DFCI_ASSIST_SLUGS = {
    "accelerator": "acr",
    "alicia": "alc",
    "boogiepop": "bog",
    "celty": "crt",
    "dokuro": "dok",
    "enju": "aen",
    "erio": "ero",
    "froleytia": "fro",
    "haruyuki": "har",
    "holo": "hol",
    "innocent charm": "ino",
    "izaya": "izy",
    "iriya": "iry",
    "uiharu": "uih",
    "kino": "kin",
    "kojou": "akj",
    "kouko": "kgk",
    "kuroneko": "kro",
    "leafa": "lea",
    "llenn": "ren",
    "mashiro": "mas",
    "miyuki": "smy",
    "pai": "pai",
    "rusian": "rus",
    "ryuuji": "tks",
    "sadao": "mou",
    "tatsuya": "sbt",
    "tomo": "asm",
    "touma": "tom",
    "wilhelmina": "wil",
    "zero": "zer",
}

def _format_boost_char_display(game_code: str, raw_name: str) -> str:
    """Formats CamelCase MAAB names like 'EternalFlame' -> 'Eternal Flame' for display."""
    clean = raw_name.strip()
    if game_code.lower() == "maab":
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", clean)
    return clean

def _fetch_all_boost_videos(base_url: str, endpoint: str = "/api/getAllVideos") -> list[dict]:
    """Fetches and caches all match objects from Ignite Boost or Enchant Boost."""
    clean_base = base_url.rstrip("/")
    cache_key = f"{clean_base}{endpoint}"
    now = time.time()

    if cache_key in _BOOST_CACHE:
        ts, videos = _BOOST_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return videos

    resp = requests.get(
        f"{clean_base}{endpoint}",
        headers={
            "User-Agent": "ReplayDiscBot/1.0",
            "Accept": "application/json",
        },
        timeout=15,
    )
    resp.raise_for_status()

    try:
        payload = resp.json()
    except ValueError:
        print(f"Boost endpoint {clean_base}{endpoint} returned non-JSON (status {resp.status_code})")
        return []

    videos = payload.get("videos") if isinstance(payload, dict) else payload
    videos = videos or []

    _BOOST_CACHE[cache_key] = (now, videos)
    return videos

def _build_boost_icon_url(
    game_code: str, base_url: str, name: str | None, is_assist: bool = False
) -> str | None:
    if not name or name.strip() in {"", "-"}:
        return None

    clean_name = name.strip()
    clean_base = base_url.rstrip("/")

    # Million Arthur: Arcana Blood (enchant-boost.net)
    if game_code.lower() == "maab":
        return f"{clean_base}/assets/img/Characters/{quote(clean_name)}.png"

    # Dengeki Bunko: Fighting Climax / Ignition (ignite-boost.net)
    slug_map = DFCI_ASSIST_SLUGS if is_assist else DFCI_CHAR_SLUGS
    folder = "asst-menu" if is_assist else "char-menu"
    slug = slug_map.get(clean_name.lower())
    if not slug:
        return None
    return f"{clean_base}/assets/{folder}/sm/{slug}.webp"

def _normalize_boost_match(raw: dict, game_code: str, game_name: str, base_url: str) -> dict:
    """Converts an Ignite Boost or Enchant Boost match dict into your unified ReplayLayout schema."""
    p1_char = (raw.get("char1") or "").strip()
    p1_assist = (raw.get("assist1") or "").strip()
    p2_char = (raw.get("char2") or "").strip()
    p2_assist = (raw.get("assist2") or "").strip()

    p1_pairs = [
        (
            _format_boost_char_display(game_code, c),
            _build_boost_icon_url(game_code, base_url, c, is_assist=is_asst),
        )
        for c, is_asst in ((p1_char, False), (p1_assist, True))
        if c and c != "-"
    ]
    p2_pairs = [
        (
            _format_boost_char_display(game_code, c),
            _build_boost_icon_url(game_code, base_url, c, is_assist=is_asst),
        )
        for c, is_asst in ((p2_char, False), (p2_assist, True))
        if c and c != "-"
    ]

    p1_team = [c for c, _ in p1_pairs]
    p1_icons = [url for _, url in p1_pairs]
    p2_team = [c for c, _ in p2_pairs]
    p2_icons = [url for _, url in p2_pairs]

    p1_name = (raw.get("player1") or "").strip() or "Unknown"
    p2_name = (raw.get("player2") or "").strip() or "Unknown"
    if p1_name == "-":
        p1_name = "Unknown"
    if p2_name == "-":
        p2_name = "Unknown"

    # Ignite Boost uses 'version' (1=DFC, 2=DFCI); Enchant Boost uses 'type' ('Tournament', 'Casuals', 'Netplay')
    ver = raw.get("version")
    match_type = (raw.get("type") or "").strip()
    if ver == 2:
        tag = "DFCI"
    elif ver == 1:
        tag = "DFC"
    else:
        tag = match_type

    return {
        "id": raw.get("_id"),
        "game_code": game_code.lower(),
        "game_name": game_name,
        "p1_name": p1_name,
        "p1_chars": p1_team,
        "p2_name": p2_name,
        "p2_chars": p2_team,
        "video_link": raw.get("link") or "",
        "upload_date": raw.get("matchDate") or "",
        "tag": tag,
        "p1_icon_url": p1_icons[0] if p1_icons else None,
        "p2_icon_url": p2_icons[0] if p2_icons else None,
        "p1_icon_urls": p1_icons,
        "p2_icon_urls": p2_icons,
    }

def search_boost_matches(
    game_code: str,
    game_name: str,
    base_url: str,
    endpoint: str = "/api/getAllVideos",
    version: int | None = None,
    character: str | None = None,
    character2: str | None = None,
    player: str | None = None,
    player2: str | None = None,
    max_results: int = 200,
) -> list[dict]:
    """Filters cached Ignite/Enchant Boost videos by version, character(s)/assist(s), and player(s)."""
    all_videos = _fetch_all_boost_videos(base_url, endpoint=endpoint)

    c1_parts = parse_team_query(character)
    c2_parts = parse_team_query(character2)
    p1_q = player.lower().strip() if player else ""
    p2_q = player2.lower().strip() if player2 else ""

    results = []
    for raw in all_videos:
        if version is not None and raw.get("version") != version:
            continue

        match = _normalize_boost_match(raw, game_code, game_name, base_url)

        # 1. Player & Player 2 filter (either side)
        p1_lower = match["p1_name"].lower()
        p2_lower = match["p2_name"].lower()

        if p1_q:
            in_p1 = p1_q in p1_lower
            in_p2 = p1_q in p2_lower
            if not (in_p1 or in_p2):
                continue
            if p2_q:
                if not ((in_p1 and p2_q in p2_lower) or (in_p2 and p2_q in p1_lower)):
                    continue
        elif p2_q:
            if not (p2_q in p1_lower or p2_q in p2_lower):
                continue

        # 2. Character & Opponent filter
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

    results.sort(key=lambda m: m.get("upload_date", ""), reverse=True)
    return results[:max_results]

def get_boost_autocomplete_options(
    base_url: str, endpoint: str = "/api/getAllVideos", version: int | None = None
) -> tuple[list[str], list[str]]:
    """Extracts sorted unique characters/assists and player tags from Ignite/Enchant Boost."""
    all_videos = _fetch_all_boost_videos(base_url, endpoint=endpoint)
    game_code = "maab" if "enchant-boost" in base_url.lower() else "dfci"
    chars = set()
    players = set()

    for raw in all_videos:
        if version is not None and raw.get("version") != version:
            continue

        for k in ("char1", "char2", "assist1", "assist2"):
            val = (raw.get(k) or "").strip()
            if val and val != "-":
                chars.add(_format_boost_char_display(game_code, val))

        for k in ("player1", "player2"):
            val = (raw.get(k) or "").strip()
            if val and val != "-":
                players.add(val)

    return sorted(chars), sorted(players)