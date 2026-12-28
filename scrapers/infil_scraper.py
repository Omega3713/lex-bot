from bs4 import BeautifulSoup
from pathlib import Path
import requests
from urllib.parse import quote
import re
import json

GLOSSARY_JSON_URL = "https://glossary.infil.net/json/glossary.json"
ROOT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT_DIR / "cache/glossary"
CACHE_PATH = CACHE_DIR / "infil_glossary.json"

def load_infil_glossary(force_refresh: bool = False) -> list[dict]:
    """Downloads and caches the Infil Fighting Game Glossary JSON in the root cache folder."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if CACHE_PATH.exists() and not force_refresh:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    resp = requests.get(GLOSSARY_JSON_URL, headers={"User-Agent": "ReplayDiscBot/1.0"}, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    return data

def format_infil_text(raw_text: str, link_terms: bool = False) -> str:
  """Converts Infil's custom !<'...'>, ?<'...'>, and HTML tags into clean Discord Markdown."""
  if not raw_text:
    return ""

  text = raw_text

  # 1. Convert ?<'url','label'> -> [label](url)
  text = re.sub(
      r"\?<'([^']+)','([^']+)'>",
      r"[\2](\1)",
      text,
  )

  # 2. Convert !<'target','label'> and !<'target'> -> either clickable glossary link or bold text
  def replace_term_tag(match: re.Match) -> str:
    target = match.group(1)
    label = match.group(2) or target
    if link_terms:
      url = f"https://glossary.infil.net/{quote(target)}"
      return f"[{label}]({url})"
    return f"**{label}**"

  text = re.sub(
      r"!<'([^']+)'(?:,'([^']+)')?>",
      replace_term_tag,
      text,
  )

  # 3. Convert HTML formatting (<br>, <em>, <strong>, <a>) to Discord Markdown
  text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
  text = re.sub(r"</?(?:em|i)>", "*", text, flags=re.IGNORECASE)
  text = re.sub(r"</?(?:strong|b)>", "**", text, flags=re.IGNORECASE)

  # Convert remaining <a href="...">label</a> tags to [label](url)
  soup = BeautifulSoup(text, "lxml")
  for a in soup.find_all("a", href=True):
    a.replace_with(f"[{a.get_text()}]({a['href']})")

  return soup.get_text().strip()

if __name__ == "__main__":
    map = {"GEN": 11121}
    #print(scrapeTerm(map))
    print(load_infil_glossary())