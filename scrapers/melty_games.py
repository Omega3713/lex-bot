import re
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

_MELTY_PAGE_CACHE: dict[tuple, tuple[float, BeautifulSoup]] = {}
_MELTY_META_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_TTL_SECONDS = 600

MOON_CODE_TO_PREFIX = {
    "c": "C",
    "h": "H",
    "f": "F",
}

MOON_NAME_TO_CODE = {
    "c": "c",
    "crescent": "c",
    "h": "h",
    "half": "h",
    "f": "f",
    "full": "f",
}

def _fetch_melty_soup(base_url: str, params: dict) -> BeautifulSoup:
    sorted_params = tuple(sorted((k, str(v)) for k, v in params.items() if v))
    cache_key = (base_url.rstrip("/"), sorted_params)
    now = time.time()

    if cache_key in _MELTY_PAGE_CACHE:
        ts, soup = _MELTY_PAGE_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return soup

    resp = requests.get(
        f"{base_url.rstrip('/')}/",
        params=dict(sorted_params),
        headers={"User-Agent": "ReplayDiscBot/1.0"},
        timeout=10,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "lxml")
    _MELTY_PAGE_CACHE[cache_key] = (now, soup)
    return soup

def get_melty_metadata(base_url: str) -> dict:
    """Extracts character slug<->name maps, moon availability, and player list."""
    key = base_url.rstrip("/")
    now = time.time()

    if key in _MELTY_META_CACHE:
        ts, meta = _MELTY_META_CACHE[key]
        if now - ts < CACHE_TTL_SECONDS:
            return meta

    soup = _fetch_melty_soup(base_url, {"page": 1})

    slug_to_name = {}
    name_to_slug = {}
    char_select = soup.find("select", id="p1char")
    if char_select:
        for opt in char_select.find_all("option"):
            val = (opt.get("value") or "").strip()
            label = opt.get_text(strip=True)
            if val and label:
                slug_to_name[val.lower()] = label
                name_to_slug[label.lower()] = val

    has_moons = bool(soup.find("select", id="p1moon"))

    # Build character autocomplete list (includes C-/H-/F- variants when on MBAACC)
    char_names = []
    for name in sorted(slug_to_name.values()):
        char_names.append(name)
        if has_moons:
            for prefix in ("C", "H", "F"):
                char_names.append(f"{prefix}-{name}")

    players = []
    datalist = soup.find("datalist", id="p1name-list")
    if datalist:
        players = [
            (opt.get("value") or "").strip()
            for opt in datalist.find_all("option")
            if (opt.get("value") or "").strip()
        ]

    meta = {
        "slug_to_name": slug_to_name,
        "name_to_slug": name_to_slug,
        "has_moons": has_moons,
        "char_names": char_names,
        "players": sorted(set(players)),
    }
    _MELTY_META_CACHE[key] = (now, meta)
    return meta

def _resolve_melty_char_and_moon(
    char_input: str | None, name_to_slug: dict[str, str]
) -> tuple[str, str]:
    """Splits inputs like 'C-Riesbyfe' or 'Crescent Riesbyfe' into (char_slug, moon_code)."""
    if not char_input:
        return "", ""

    q = char_input.strip()
    moon_code = ""

    # Match prefixes like 'C-Riesbyfe', 'F-Nanaya', 'H Riesbyfe', or 'Crescent Riesbyfe'
    m = re.match(r"^(crescent|half|full|[chf])[\s\-]+(.+)$", q, flags=re.IGNORECASE)
    if m:
        moon_code = MOON_NAME_TO_CODE.get(m.group(1).lower(), "")
        q = m.group(2).strip()

    q_lower = q.lower()
    if q_lower in name_to_slug:
        return name_to_slug[q_lower], moon_code

    for name_lower, slug in name_to_slug.items():
        if q_lower in name_lower or q_lower == slug.lower():
            return slug, moon_code

    return "", moon_code

def search_melty_matches(
    game_code: str,
    base_url: str,
    character: str | None = None,
    character2: str | None = None,
    player: str | None = None,
    player2: str | None = None,
    max_pages: int = 3,
) -> list[dict]:
    """Queries melty.games (MBTL & MBAACC, including Moon styles) and returns normalized match dicts."""
    meta = get_melty_metadata(base_url)
    slug_to_name = meta["slug_to_name"]
    name_to_slug = meta["name_to_slug"]

    c1_slug, m1_code = _resolve_melty_char_and_moon(character, name_to_slug)
    c2_slug, m2_code = _resolve_melty_char_and_moon(character2, name_to_slug)

    query_sets = []
    base_params = {}
    if c1_slug:
        base_params["p1char"] = c1_slug
    if m1_code:
        base_params["p1moon"] = m1_code
    if c2_slug:
        base_params["p2char"] = c2_slug
    if m2_code:
        base_params["p2moon"] = m2_code
    if player:
        base_params["p1name"] = player.strip()
    if player2:
        base_params["p2name"] = player2.strip()

    query_sets.append(base_params)

    # Also query swapped P1/P2 sides when any filter is active so P2-side matches are included
    if base_params:
        swapped = {}
        if c1_slug:
            swapped["p2char"] = c1_slug
        if m1_code:
            swapped["p2moon"] = m1_code
        if c2_slug:
            swapped["p1char"] = c2_slug
        if m2_code:
            swapped["p1moon"] = m2_code
        if player:
            swapped["p2name"] = player.strip()
        if player2:
            swapped["p1name"] = player2.strip()
        if swapped != base_params:
            query_sets.append(swapped)

    results = []
    seen_keys = set()

    for q_params in query_sets:
        for page in range(1, max_pages + 1):
            soup = _fetch_melty_soup(base_url, {**q_params, "page": page})
            table = soup.find("table", class_="result-table")
            if not table or not table.find("tbody"):
                break

            rows = table.find("tbody").find_all("tr")
            if not rows:
                break

            for tr in rows:
                date_td = tr.find("td", class_="match-date")
                upload_date = date_td.get_text(strip=True) if date_td else ""

                p1_div = tr.find("div", class_="player-1")
                p2_div = tr.find("div", class_="player-2")
                if not p1_div or not p2_div:
                    continue

                p1_name = p1_div.find("span").get_text(strip=True) if p1_div.find("span") else "Unknown"
                p2_name = p2_div.find("span").get_text(strip=True) if p2_div.find("span") else "Unknown"

                p1_img = p1_div.find("img", class_="d-sm-img") or p1_div.find("img")
                p2_img = p2_div.find("img", class_="d-sm-img") or p2_div.find("img")
                p1_src = p1_img["src"] if p1_img and p1_img.get("src") else ""
                p2_src = p2_img["src"] if p2_img and p2_img.get("src") else ""

                p1_slug = p1_src.split("/")[-1].rsplit(".", 1)[0].lower() if p1_src else ""
                p2_slug = p2_src.split("/")[-1].rsplit(".", 1)[0].lower() if p2_src else ""

                p1_char_name = slug_to_name.get(p1_slug, p1_slug.upper())
                p2_char_name = slug_to_name.get(p2_slug, p2_slug.upper())

                # Prepend Moon style ('C-', 'H-', 'F-') if <img class="moon" src="img/moons/c.png"> is present
                p1_moon_img = p1_div.find("img", class_="moon")
                if p1_moon_img and p1_moon_img.get("src") and p1_char_name:
                    m_code = p1_moon_img["src"].split("/")[-1].rsplit(".", 1)[0].lower()
                    m_prefix = MOON_CODE_TO_PREFIX.get(m_code)
                    if m_prefix:
                        p1_char_name = f"{m_prefix}-{p1_char_name}"

                p2_moon_img = p2_div.find("img", class_="moon")
                if p2_moon_img and p2_moon_img.get("src") and p2_char_name:
                    m_code = p2_moon_img["src"].split("/")[-1].rsplit(".", 1)[0].lower()
                    m_prefix = MOON_CODE_TO_PREFIX.get(m_code)
                    if m_prefix:
                        p2_char_name = f"{m_prefix}-{p2_char_name}"

                vod_a = tr.find("a", href=True)
                video_link = vod_a["href"] if vod_a else ""

                tags = [t.get_text(strip=True) for t in tr.find_all("span", class_="tag")]
                tag_str = " • ".join(tags)

                dedup_key = (video_link, p1_name, p2_name)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                results.append({
                    "id": video_link,
                    "game_code": game_code.lower(),
                    "game_name": (
                        "Melty Blood: Type Lumina"
                        if game_code.lower() == "mbtl"
                        else "Melty Blood Actress Again Current Code"
                    ),
                    "p1_name": p1_name,
                    "p1_chars": [p1_char_name] if p1_char_name else [],
                    "p2_name": p2_name,
                    "p2_chars": [p2_char_name] if p2_char_name else [],
                    "video_link": video_link,
                    "upload_date": upload_date,
                    "tag": tag_str,
                    "p1_icon_url": urljoin(base_url, p1_src) if p1_src else None,
                    "p2_icon_url": urljoin(base_url, p2_src) if p2_src else None,
                })

            has_next = any(
                a.get_text(strip=True).lower() == "next"
                and "ms-disabled" not in (a.get("class") or [])
                for a in soup.select(".ms-pagination a")
            )
            if not has_next:
                break

    results.sort(key=lambda m: m.get("upload_date", ""), reverse=True)
    return results

def get_melty_autocomplete_options(base_url: str) -> tuple[list[str], list[str]]:
    """Returns (sorted_characters_with_moons, sorted_players)."""
    meta = get_melty_metadata(base_url)
    return meta["char_names"], meta["players"]