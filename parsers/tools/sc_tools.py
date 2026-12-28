from parsers.tools.parse_tools import *
from constants import IGNORED_HEADERS

def scrape_supercombo_images(char: str, game_data: dict) -> dict[str, list[str]]:
    """Maps normalized move names & inputs to all sprites in a SuperCombo move container."""
    if not game_data.get("wiki_url") or len(game_data["wiki_url"]) < 2:
        return {}

    base_url = game_data["wiki_url"][0]
    page_url = f"{base_url}{game_data['wiki_url'][1]}/{char.replace(' ', '_')}"

    try:
        resp = requests.get(
            page_url,
            headers={"User-Agent": "ReplayDiscBot/1.0"},
            timeout=10,
        )
        if resp.status_code != 200:
            return {}
    except requests.RequestException:
        return {}

    soup = BeautifulSoup(resp.content, "lxml")
    image_map = {}

    # Matches 3S ('movedata-iconscol'), SF6 ('movedata-flex-image-container'), and HFTF ('movedata-box')
    containers = soup.find_all(
        "div",
        class_=["movedata-iconscol", "movedata-flex-image-container"],
    )

    for box in containers:
        sprites, _ = extract_sprites(box, base_url, min_size=25)
        if not sprites:
            continue

        # Combine title tags AND plain div text (catches SF6's '5HP' / 'j.HP' lines)
        titles = [
            tag.get_text(strip=True)
            for tag in box.find_all(["th", "b", "strong", "big", "h3", "h4", "small"])
            if 2 <= len(tag.get_text(strip=True)) <= 45
        ]
        titles.extend(s for s in box.stripped_strings if 2 <= len(s) <= 25)

        for title in titles:
            norm_title = norm_move_key(title)
            if norm_title and norm_title not in IGNORED_HEADERS:
                image_map[norm_title] = sprites

    return image_map


def find_sprites_for_move(
    move_name: str, move_input: str, image_map: dict[str, list[str]]
) -> list[str]:
    """Matches a FAT JSON move to its scraped SuperCombo sprites by input, name, or base move name."""
    # 1. Direct match on input or full move name
    for candidate in (move_input, move_name):
        key = norm_move_key(candidate)
        if key in image_map:
            return image_map[key]

    # 2. Strip 'EX', 'OD', button strengths (LP/MP/HP/etc.), and parenthetical modifiers like (Hold) or (Mash)
    base_name = re.sub(
        r"\([^)]*\)|\b(lp|mp|hp|lk|mk|hk|ex|od|l|m|h)\b",
        "",
        move_name,
        flags=re.IGNORECASE,
    )
    base_key = norm_move_key(base_name)
    if base_key in image_map:
        return image_map[base_key]

    return []

def expand_inline_variants(raw_stats: dict[str, str]) -> dict[str, dict[str, str]]:
    """Splits cells with 'A=11\\nB=15\\nC=23' into separate {'A': {...}, 'B': {...}, 'C': {...}} dicts.
    Returns {'': raw_stats} if no inline variant prefixes exist.
    """
    variant_order = []
    parsed_cells: dict[str, dict[str, str] | str] = {}

    for stat_name, cell_text in raw_stats.items():
        lines = [ln.strip() for ln in cell_text.splitlines() if ln.strip()]
        per_var = {}

        for ln in lines:
            # Match patterns like 'A=11', 'B=-5', 'EX=8', 'S=10'
            m = re.match(r"^([A-Za-z0-9\[\]+]{1,4})\s*=\s*(.+)$", ln)
            if m:
                var_label, val = m.group(1).strip(), m.group(2).strip()
                per_var[var_label] = val
                if var_label not in variant_order:
                    variant_order.append(var_label)

        # If every line in this cell had a 'Variant=' prefix, store as a dict; otherwise treat as shared
        if per_var and len(per_var) == len(lines):
            parsed_cells[stat_name] = per_var
        else:
            parsed_cells[stat_name] = " / ".join(lines) if lines else "-"

    # No inline variants found -> return single unsplit move
    if not variant_order:
        return {"": {k: (v if isinstance(v, str) else "-") for k, v in parsed_cells.items()}}

    # Build one complete stat dict per detected variant ('A', 'B', 'C'), broadcasting shared values
    expanded = {}
    for var in variant_order:
        expanded[var] = {}
        for stat_name, val in parsed_cells.items():
            if isinstance(val, dict):
                expanded[var][stat_name] = val.get(var, "-")
            else:
                expanded[var][stat_name] = val

    return expanded