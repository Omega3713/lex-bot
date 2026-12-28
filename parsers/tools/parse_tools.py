from bs4 import BeautifulSoup, Tag
import requests
import re
from urllib.parse import urljoin
from constants import SUBPAGE_CANDIDATES

def norm_move_key(text: str) -> str:
    """Normalizes move names and inputs across 3S, SF6, and FAT JSON."""
    s = text.lower().strip()
    s = re.sub(r"(?<!\d)5(?=[lmhpksd]{1,2}\b)", "", s)
    s = re.sub(r"\bj\.?\s*([lmh][pk])\b", r"8\1", s)

    for pattern, repl in (
        (r"\bstand\b|\bst\.?\b", "standing"),
        (r"\bcrouch\b|\bcr\.?\b", "crouching"),
        (r"\bjump\b", "jumping"),
        (r"\blp\b", "light punch"),
        (r"\bmp\b", "medium punch"),
        (r"\bhp\b", "heavy punch"),
        (r"\blk\b", "light kick"),
        (r"\bmk\b", "medium kick"),
        (r"\bhk\b", "heavy kick"),
    ):
        s = re.sub(pattern, repl, s)

    return re.sub(r"[^a-z0-9]", "", s)

def fetch_character_soup(base_char_url: str) -> tuple[BeautifulSoup | None, str]:
    """Tries common wiki subpage URLs until one returns HTTP 200."""
    headers = {"User-Agent": "ReplayDiscBot/1.0 (FGC Frame Data Lookup)"}
    for suffix in SUBPAGE_CANDIDATES:
        target_url = f"{base_char_url}{suffix}"
        resp = requests.get(target_url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return BeautifulSoup(resp.content, "lxml"), target_url
    return None, ""

def build_character_urls(base_wiki_url: str, char: str, char_type: str) -> list[str]:
    clean_char = char.replace(" ", "_")
    root_url = f"{base_wiki_url}/{clean_char}"

    # If Normal or empty, only check the root character page
    if not char_type or char_type in ("Normal", "Default"):
        return [root_url]

    clean_type = char_type.replace(" ", "_")
    return [
        f"{root_url}/{clean_type}",
        f"{base_wiki_url}/{clean_type}_{clean_char}",
        root_url,
    ]

def extract_sprites(container_tag: Tag, base_url: str, min_size: int = 35) -> tuple[list[str], dict[str, str]]:
    """Extracts move sprites/hitboxes (ignoring small input icons) and maps normalized captions to URLs."""
    if not container_tag:
        return [], {}

    sprites = []
    caption_to_img = {}

    for img in container_tag.find_all("img"):
        w = img.get("width")
        h = img.get("height")
        if (w and str(w).isdigit() and int(w) < min_size) or (h and str(h).isdigit() and int(h) < min_size):
            continue

        raw_src = (
            img["srcset"].split(",")[-1].strip().split()[0]
            if img.get("srcset")
            else img.get("src", "")
        )
        if not raw_src:
            continue

        full_url = urljoin(base_url, raw_src)
        if full_url not in sprites:
            sprites.append(full_url)

        cap_text = ""
        fig = img.find_parent("figure")
        if fig:
            figcap = fig.find("figcaption")
            if figcap and figcap.get_text(strip=True):
                cap_text = figcap.get_text(strip=True)
            elif fig.parent:
                span_cap = fig.parent.find("span", class_="caption")
                if span_cap:
                    cap_text = span_cap.get_text(strip=True)

        if cap_text:
            norm_cap = re.sub(r"[^a-z0-9]", "", cap_text.lower())
            if norm_cap:
                caption_to_img[norm_cap] = full_url

    return sprites, caption_to_img

def extract_text_with_inputs(tag: Tag, image_src_map: dict[str, str] | None = None) -> str:
    """Converts input <img> tags via alt text (or optional src filename map), preserves <br> breaks, and cleans notation."""
    if not tag:
        return ""

    clone = BeautifulSoup(str(tag), "lxml")

    for br in clone.find_all("br"):
        br.replace_with("\n")
    for block in clone.find_all(["div", "p"]):
        block.append(" ")

    for img in clone.find_all("img"):
        alt_text = (img.get("alt") or "").strip()
        if alt_text:
            img.replace_with(alt_text)
        elif image_src_map and img.get("src"):
            src = img["src"]
            # Match either exact src path OR normalized filename (e.g. 'FS_L.png' inside '25px-FS_L.png')
            mapped = image_src_map.get(src)
            if not mapped:
                filename = src.split("/")[-1]
                clean_filename = re.sub(r"^\d+px-", "", filename)
                mapped = image_src_map.get(clean_filename)
            if mapped:
                img.replace_with(mapped)

    cleaned_lines = []
    for raw_line in clone.get_text().splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        line = re.sub(r"(\d)\s+(?=\d)", r"\1", line)
        line = re.sub(r"\bAdd\s*(?=\d)", "", line, flags=re.IGNORECASE)
        line = re.sub(r"(\d)\s*\+\s*([A-Za-z])", r"\1\2", line)
        line = re.sub(r"([A-Za-z0-9])\s*\+\s*([A-Za-z])", r"\1+\2", line)
        line = re.sub(r"\s*\bor\b\s*", " or ", line, flags=re.IGNORECASE)
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines)

def normalize_aerial_prefix(move_str: str) -> str:
    """Converts 'Aerial 236EX', 'Air Only 236L', or '236L (Air Only)' into 'j.236...'."""
    s = move_str.strip()

    if re.search(r"\(\s*(?:air\s*only|aerial)\s*\)", s, flags=re.IGNORECASE):
        s = re.sub(r"\s*\(\s*(?:air\s*only|aerial)\s*\)", "", s, flags=re.IGNORECASE).strip()
        if not s.lower().startswith("j."):
            s = f"j.{s}"
        return s

    return re.sub(r"^(?:air\s*only|aerial|air)\s+(?=\d|[a-z])", "j.", s, flags=re.IGNORECASE)


def split_primary_and_alt_input(base_input: str, variant_label: str = "") -> tuple[str, str]:
    """Splits primary input and alternate input (e.g., ('236L/M/H', 'L / 5S (Slow)') -> ('236L', '5S'))."""
    is_air = bool(re.search(r"\b(?:air\s*only|aerial)\b", base_input, flags=re.IGNORECASE))
    base = re.sub(r"\s*\([^)]*\)", "", base_input).strip()
    base = normalize_aerial_prefix(base)
    base = re.sub(r"([A-Za-z0-9])\s*\+\s*([A-Za-z])", r"\1+\2", base)

    alt_input = ""
    if re.search(r"\bor\b", base, flags=re.IGNORECASE):
        or_parts = re.split(r"\s*\bor\b\s*", base, maxsplit=1, flags=re.IGNORECASE)
        base = or_parts[0].strip()
        alt_input = or_parts[1].strip()

    clean_var = re.sub(r"\s*\([^)]*\)", "", variant_label).strip()
    if "/" in clean_var:
        slash_parts = [p.strip() for p in clean_var.split("/") if p.strip()]
        clean_var = slash_parts[0]
        if len(slash_parts) > 1:
            alt_input = " / ".join(slash_parts[1:])

    if not clean_var or clean_var.lower() == base.lower():
        primary = base
    elif clean_var.startswith("~"):
        clean_base = re.sub(r"\s*[LMHABC](/[LMHSABC+]+)+$", "C", base)
        primary = f"{clean_base}{clean_var}"
    elif re.search(r"[LMHABC]\s*/\s*[LMHSABC+]", base) and clean_var in {
        "L", "M", "H", "S", "A", "B", "C", "EX", "[B]", "[C]"
    }:
        stem = re.sub(r"\s*[LMHABC](\s*/\s*[LMHSABC+]+)+$", "", base).strip()
        primary = f"{stem}{clean_var}"
    elif re.search(r"X$", base) and clean_var in {
        "L", "M", "H", "S", "D", "A", "B", "C", "EX", "[B]", "[C]"
    }:
        primary = re.sub(r"X$", clean_var, base)
    elif re.match(r"^[fc]\.[ABC]$", clean_var) and (
        base.endswith("X") or re.search(r"A/B(/C)?$", base)
    ):
        prefix, btn = clean_var.split(".")
        stem = base[:-1] if base.endswith("X") else re.sub(r"A/B(/C)?$", "", base)
        primary = f"{prefix}.{stem}{btn}"
    else:
        primary = clean_var if any(c.isdigit() for c in clean_var) else f"{base} ({clean_var})"

    primary = normalize_aerial_prefix(primary)
    if is_air and not primary.lower().startswith("j."):
        primary = f"j.{primary}"

    return primary, alt_input