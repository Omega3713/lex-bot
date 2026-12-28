import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from utils.replay_helpers import parse_team_query, team_matches

_STR_PAGE_CACHE: dict[tuple, tuple[float, BeautifulSoup]] = {}
_STR_META_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_TTL_SECONDS = 600

def _fetch_str_soup(base_url: str, params: dict) -> BeautifulSoup:
    sorted_params = tuple(sorted((k, str(v)) for k, v in params.items() if v))
    cache_key = (base_url.rstrip("/"), sorted_params)
    now = time.time()

    if cache_key in _STR_PAGE_CACHE:
        ts, soup = _STR_PAGE_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return soup

    resp = requests.get(
        f"{base_url.rstrip('/')}/",
        params=dict(sorted_params),
        headers={"User-Agent": "ReplayDiscBot/1.0"},
        timeout=12,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "lxml")
    _STR_PAGE_CACHE[cache_key] = (now, soup)
    return soup

def get_str_metadata(base_url: str) -> dict:
    """Extracts the 18 Skullgirls character code<->name maps and recent players from slowtrainroll.in."""
    key = base_url.rstrip("/")
    now = time.time()

    if key in _STR_META_CACHE:
        ts, meta = _STR_META_CACHE[key]
        if now - ts < CACHE_TTL_SECONDS:
            return meta

    soup = _fetch_str_soup(base_url, {"page": 1})

    code_to_name = {}
    name_to_code = {}
    char_select = soup.find("select", id="id_p1char1")
    if char_select:
        for opt in char_select.find_all("option"):
            val = (opt.get("value") or "").strip()
            label = opt.get_text(strip=True)
            if val and val not in {"Any", "N"} and label:
                code_to_name[val.upper()] = label
                name_to_code[label.lower()] = val.upper()

    players = set()
    for td in soup.find_all("td", class_="name"):
        p_name = td.get_text(strip=True)
        if p_name:
            players.add(p_name)

    meta = {
        "code_to_name": code_to_name,
        "name_to_code": name_to_code,
        "char_names": sorted(code_to_name.values()),
        "players": sorted(players),
    }
    _STR_META_CACHE[key] = (now, meta)
    return meta

def _resolve_str_char_codes(
    team_query: str | None, name_to_code: dict[str, str]
) -> list[str]:
    """Resolves up to 3 comma-separated Skullgirls character names into 2-letter codes (e.g. ['MF', 'FI', 'BB'])."""
    parts = parse_team_query(team_query)
    codes = []
    for part in parts[:3]:
        q = part.lower().strip()
        if q in name_to_code:
            codes.append(name_to_code[q])
            continue
        for name_lower, code in name_to_code.items():
            if q in name_lower or q == code.lower():
                codes.append(code)
                break
    return codes

def search_str_matches(
    game_code: str,
    base_url: str,
    character: str | None = None,
    character2: str | None = None,
    player: str | None = None,
    player2: str | None = None,
    max_pages: int = 3,
) -> list[dict]:
    """Queries slowtrainroll.in (1v1, 2v2, and 3v3 Skullgirls teams) and returns normalized match dicts."""
    meta = get_str_metadata(base_url)
    code_to_name = meta["code_to_name"]
    name_to_code = meta["name_to_code"]

    c1_codes = _resolve_str_char_codes(character, name_to_code)
    c2_codes = _resolve_str_char_codes(character2, name_to_code)

    base_params = {}
    for idx, code in enumerate(c1_codes, start=1):
        base_params[f"p1char{idx}"] = code
    for idx, code in enumerate(c2_codes, start=1):
        base_params[f"p2char{idx}"] = code
    if player:
        base_params["p1name"] = player.strip()
    if player2:
        base_params["p2name"] = player2.strip()

    query_sets = [base_params]

    # Query swapped P1/P2 sides when any filter is active so matches where the team/player is on P2 are included
    if base_params:
        swapped = {}
        for idx, code in enumerate(c1_codes, start=1):
            swapped[f"p2char{idx}"] = code
        for idx, code in enumerate(c2_codes, start=1):
            swapped[f"p1char{idx}"] = code
        if player:
            swapped["p2name"] = player.strip()
        if player2:
            swapped["p1name"] = player2.strip()
        if swapped != base_params:
            query_sets.append(swapped)

    c1_parts = parse_team_query(character)
    c2_parts = parse_team_query(character2)

    results = []
    seen_keys = set()

    for q_params in query_sets:
        for page in range(1, max_pages + 1):
            soup = _fetch_str_soup(base_url, {**q_params, "page": page})
            table = soup.find("table")
            if not table:
                break

            current_event = ""
            current_date = ""
            found_match_rows = 0

            for tr in table.find_all("tr"):
                row_classes = tr.get("class") or []

                # Event header row (<tr class="event"><th class="name">...</th><th class="date">...</th></tr>)
                if "event" in row_classes:
                    ev_th = tr.find("th", class_="name")
                    dt_th = tr.find("th", class_="date")
                    current_event = ev_th.get_text(strip=True) if ev_th else ""
                    current_date = dt_th.get_text(strip=True) if dt_th else ""
                    continue

                p1_td = tr.select_one("td.name.p1")
                p2_td = tr.select_one("td.name.p2")
                if not p1_td or not p2_td:
                    continue

                found_match_rows += 1
                p1_name = p1_td.get_text(strip=True) or "Unknown"
                p2_name = p2_td.get_text(strip=True) or "Unknown"

                p1_team_td = tr.select_one("td.team.p1")
                p2_team_td = tr.select_one("td.team.p2")

                def _parse_team_td(team_td) -> tuple[list[str], list[str]]:
                    if not team_td:
                        return [], []
                    names = []
                    icons = []
                    for span in team_td.find_all("span", class_="icon"):
                        # Class list looks like ['icon', 'MF'] -> extract 'MF'
                        code = next(
                            (c.upper() for c in (span.get("class") or []) if c != "icon"),
                            "",
                        )
                        char_label = (
                            span.get("title")
                            or code_to_name.get(code)
                            or code
                        )
                        if char_label:
                            names.append(char_label)
                            if code:
                                icons.append(
                                    f"{base_url.rstrip('/')}/static/viewer/icons_emoji/{code}.png"
                                )
                            else:
                                icons.append(None)
                    return names, icons

                p1_chars, p1_icons = _parse_team_td(p1_team_td)
                p2_chars, p2_icons = _parse_team_td(p2_team_td)

                # Local verification for multi-character team filters
                all_p1 = [c.lower() for c in p1_chars]
                all_p2 = [c.lower() for c in p2_chars]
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

                link_td = tr.find("td", class_="link")
                vod_a = link_td.find("a", href=True) if link_td else None
                video_link = vod_a["href"] if vod_a else ""

                dedup_key = (video_link, p1_name, p2_name)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                results.append({
                    "id": video_link,
                    "game_code": game_code.lower(),
                    "game_name": "Skullgirls 2nd Encore",
                    "p1_name": p1_name,
                    "p1_chars": p1_chars,
                    "p2_name": p2_name,
                    "p2_chars": p2_chars,
                    "video_link": video_link,
                    "upload_date": current_date,
                    "tag": current_event,
                    "p1_icon_url": p1_icons[0] if p1_icons else None,
                    "p2_icon_url": p2_icons[0] if p2_icons else None,
                    "p1_icon_urls": p1_icons,
                    "p2_icon_urls": p2_icons,
                })

            if found_match_rows == 0:
                break

            # Stop if there is no active next page ('›') in .pagination
            has_next = any(
                a.get_text(strip=True) == "›"
                for a in soup.select(".pagination .next a")
            )
            if not has_next:
                break

    return results

def get_str_autocomplete_options(base_url: str) -> tuple[list[str], list[str]]:
    """Returns (sorted_characters, sorted_players) from slowtrainroll.in."""
    meta = get_str_metadata(base_url)
    return meta["char_names"], meta["players"]