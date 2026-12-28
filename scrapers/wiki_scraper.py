from bs4 import BeautifulSoup
import requests
from urllib.parse import urljoin, urlparse
from parsers.parse_dl import *
from parsers.parse_fat import *
from parsers.parse_mz import *
from parsers.parse_sc import *

WIKI_PARSER_STRATEGIES = {
    "dustloop_cargo": parse_dustloop_cargo,
    "mizuumi_mbaacc": parse_mizuumi_mbaacc,
    "mizuumi_mbtl": parse_mizuumi_mbtl,
    "supercombo_box": parse_supercombo_box
}

def resolve_wiki_redirect(base_url: str, wiki_path: str) -> list[str]:
    """Resolves MediaWiki internal redirect pages (e.g., /w/SF6 -> /w/Street_Fighter_6)."""
    full_url = urljoin(base_url, wiki_path)
    headers = {"User-Agent": "ReplayDiscBot/1.0"}

    try:
        resp = requests.get(full_url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return [base_url, wiki_path]

        soup = BeautifulSoup(resp.content, "lxml")

        # 1. Primary check: MediaWiki's redirect target box (<div class="redirectMsg"><a href="...">)
        redirect_div = soup.find("div", class_="redirectMsg")
        if redirect_div:
            target_link = redirect_div.find("a", href=True)
            if target_link:
                resolved = urljoin(base_url, target_link["href"])
                parsed = urlparse(resolved)
                return [f"{parsed.scheme}://{parsed.netloc}", parsed.path.rstrip("/")]

        # 2. Secondary check: <link rel="canonical" href="..."> tag in <head>
        canonical_tag = soup.find("link", rel="canonical")
        if canonical_tag and canonical_tag.get("href"):
            resolved = urljoin(base_url, canonical_tag["href"])
            parsed = urlparse(resolved)
            return [f"{parsed.scheme}://{parsed.netloc}", parsed.path.rstrip("/")]

    except requests.RequestException:
        pass

    return [base_url, wiki_path]

def handleSearch(game_data) -> dict:
    #search dustloop, mizuumi and supercombo in order (because i feel like it)
    search_urls = [
        f"https://www.dustloop.com/wiki/index.php?search={game_data['name'].replace(' ', '+')}&title=Special%3ASearch&profile=default&fulltext=1",
        f"https://mizuumi.wiki/index.php?search={game_data['name'].replace(' ', '+')}&title=Special%3ASearch&profile=default&fulltext=1",
        f"https://wiki.supercombo.gg/index.php?search={game_data['name'].replace(' ', '+')}&title=Special%3ASearch&profile=default&fulltext=1"
    ]

    base_urls = ['/'.join(url.split('/', 3)[:3]) for url in search_urls]
    current_url = 0
    for i in range(len(search_urls)):
        page = requests.get(search_urls[i])
        if page.status_code != 200:
            print(f"Code {page.status_code} error when requesting")
        else:
            soup = BeautifulSoup(page.content, 'lxml')
            results = soup.find("ul", attrs={'class': 'mw-search-results'})
            if results == None:
                pass
            else:
                results_list = results.find_all("a")
                name_keywords = game_data['name'].split()
                for i in range(min(5,len(results_list))):
                    current_result = results_list[i]
                    keyword_found = 0
                    for j in range(len(name_keywords)):
                        if ''.join(filter(str.isalnum, name_keywords[j].lower())) in ''.join(filter(str.isalnum, current_result['title'].lower())):
                            keyword_found += 1
                    if (keyword_found / len(name_keywords)) >= 0.75:
                        game_data['wiki_url'].append(base_urls[current_url])
                        truncated_href = '/'.join(current_result['href'].split('/', 3)[:3])

                        if "mizuumi" in base_urls[current_url]:
                            stripped_name = ''.join(filter(str.isalnum, game_data['name'].lower()))
                            stripped_href = ''.join(filter(str.isalnum, current_result['href'].lower()))
                            stripped_trunc_href = ''.join(filter(str.isalnum, truncated_href.lower()))
                            if (stripped_name in stripped_href) and (stripped_name not in stripped_trunc_href):
                                truncated_href = '/'.join(current_result['href'].split('/', 4)[:4])


                        game_data['wiki_url'].append(truncated_href)
                        game_data['wiki_url'] = resolve_wiki_redirect(game_data['wiki_url'][0], game_data['wiki_url'][1])
                        return game_data
        current_url += 1
    
    return game_data

def scrapeGameData(game_data, page_content, base_url) -> dict:
    soup = BeautifulSoup(page_content, 'lxml')
    image = ''
    try:
        if "dustloop" in base_url:
            logo_panel = soup.find("div", attrs={"class": "gameinfo-logo"})
        elif "mizuumi" in base_url:
            logo_panel = soup.find("table", attrs={"class": "bullet-table"})
        elif "supercombo" in base_url:
            logo_panel = soup.find("table", attrs={"class": "infobox"})
            #image_url = base_url + logo_panel.find("a")['href']

        #if "supercombo" not in base_url:
        image = logo_panel.find("img")
        
        try:
            image_url = base_url + image["srcset"].split()[0]
        except KeyError:  # If srcset attribute isn't used.
            image_url = base_url + image["src"]
        game_data['logo_url'] = image_url
    except:
        pass
    try:
        if "dustloop" in base_url:
            try:
                char_panel = soup.find("div", attrs={'class': 'citizen-section-body'})
            except:
                char_panel = soup.find("div", id="fpbottomsection")
            
            game_name = char_panel.find('a').text
            # print(game_name)
            game_data['name'] = game_name

            try:
                char_grid = char_panel.find("div", id="footer-nav")
                char_names = char_grid.find_all('a')
                game_data['code'] = char_names[0]['title'][:char_names[0]['title'].index('/')]
            except:
                char_grid = char_panel.find("div", attrs={'class':'columns'})
                char_names = char_grid.find_all("dd")
                for i in range(len(char_names)):
                    char_names[i] = char_names[i].find("a")
                
            char_names = [name['title'][name['title'].index('/')+1:] for name in char_names]

        if "mizuumi" in base_url:
            try: 
                title_header = logo_panel.find("th")
                title_name = title_header.text.split("(")
                game_data['name'] = title_name[0]
                title_code = title_name[1].split(")")
                game_data['code'] = title_code[0]
                char_panel = soup.find("table", attrs={'class':'toccolours'})
                table_rows = char_panel.find_all("tr")
                char_names = []
                for row in table_rows:
                    if not (row.find("td", attrs={"class":"nav-header"}) or row.find("td", style="border-top:1px solid #aaa")):
                        if row.find("b"):
                            row_label = row.find("b")
                            if row_label.get_text(strip=True) not in {"General", "Advanced", "Data", "Starter and Resources", "Mechanics", "Grooves"}:

                                row_items = row.find("td", width=None)
                                if row.find("div", class_="add-hover-effect"):
                                    row_items = row.find("div", class_="add-hover-effect").find_all("span", typeof="mw:File")
                                    for item in row_items:
                                        char_names.append(item)
                                else:
                                    row_items = row_items.contents
                                    for col in row_items:
                                        if col != '\n':
                                            char_tile = col.find("span", typeof="mw:File")
                                            if char_tile != None:
                                                char_names.append(char_tile)
                        else:
                            row_items = row.find("td", width=None).contents
                            for col in row_items:
                                if col != '\n':
                                    char_tile = col.find("span", typeof="mw:File")
                                    if char_tile != None:
                                        char_names.append(char_tile)
                    
                            
            except Exception as e:
                #print(e)
                try:
                    char_span = soup.find("span", id=["The_Characters","Idols"])
                    char_panel = char_span.find_parent()
                    try:
                        char_names = char_panel.find_all("span", typeof="mw:File")
                    except:
                        char_names = char_panel.find_all("figure", typeof="mw:File")
                except:
                    char_box = soup.find_all("div", attrs={"class":"add-hover-effect"})
                    char_names = [box.find("figure",typeof="mw:File") for box in char_box]
                        
            if len(char_names) >= 1:
                for i in range(len(char_names)):
                    char_names[i] = char_names[i].find("a")
                    split_href = char_names[i]["href"].split("/")
                    char_names[i] = split_href[len(split_href)-1].replace("_"," ")
                    char_names[i] = char_names[i].split()
                    for j in range(len(char_names[i])):
                        if "%" in char_names[i][j]:
                            char_names[i][j] = chr(int(f"0x{char_names[i][j][1:]}", 16))
                    char_names[i] = " ".join(char_names[i])

        if "supercombo" in base_url:
            try:
                title_header = logo_panel.find("th")
                title_name = title_header.text.split("(")
                game_data['name'] = title_name[0]
                title_code = title_name[1].split(")")[0].split(",")
                game_data['code'] = title_code[0]
                char_panel = soup.find("table", attrs={"class":"noprint"})
                panel_rows = char_panel.find_all("tr")
                char_names = []
                for i in range(len(panel_rows)):
                    row_title = panel_rows[i].find("b") or panel_rows[i].find("a")
                    if row_title != None:
                        print(row_title.text)
                        if "Character" in row_title.text or row_title.text not in ("General", "Data", "Grooves"):
                            for char in panel_rows[i+1].find_all("a"):
                                if not char.text:
                                    char_names.append(char["title"])
                    
            except:
                pass


        
        game_data["characters"] = char_names
        game_data["char_type"].append("Normal")
    except:
        pass

    return game_data

def populateGameData(game_data) -> dict:
    try:
        # print(game_data['wiki_url'])
        base_url = game_data["wiki_url"][0]
        game_url = f"{base_url}{game_data['wiki_url'][1]}"
    except:
        # No link? yeah we couldnt find anything try something different lol
        return game_data

    page = requests.get(game_url)
    if page.status_code != 200:
        print(f"Code {page.status_code} error when requesting")
    else:
        game_data = scrapeGameData(game_data, page.content, base_url)

    return game_data

def getMoveData(char: str, char_type: str, game_data: dict) -> dict:
    if not game_data.get("wiki_url") or len(game_data["wiki_url"]) < 2:
        return {}

    base_url = game_data["wiki_url"][0]
    full_wiki_prefix = f"{base_url}{game_data['wiki_url'][1]}"

    if game_data.get("parser") == "fat_json" or game_data["code"].upper() in FAT_JSON_URLS:
            fat_moves = parse_fat_json(char, game_data)
            if fat_moves:
                return fat_moves

    preferred = game_data.get("parser")
    ordered_strategies = list(WIKI_PARSER_STRATEGIES.keys())
    if preferred in ordered_strategies:
        ordered_strategies.remove(preferred)
        ordered_strategies.insert(0, preferred)

    char_urls = build_character_urls(full_wiki_prefix, char, char_type)
    headers = {"User-Agent": "ReplayDiscBot/1.0 (FGC Frame Data Lookup)"}

    for char_url in char_urls:
        for suffix in SUBPAGE_CANDIDATES:
            target_url = f"{char_url}{suffix}"
            try:
                resp = requests.get(target_url, headers=headers, timeout=10)
            except requests.RequestException:
                continue

            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.content, "lxml")

            for strat_name in ordered_strategies:
                parser_fn = WIKI_PARSER_STRATEGIES[strat_name]
                moves_data = parser_fn(soup, base_url)

                if moves_data:
                    # Cache the winning parser name on game_data for faster future lookups
                    game_data["parser"] = strat_name
                    return moves_data

    return {}

if __name__ == "__main__":
    game_data = {
            "id": 8,
            "code": "",
            "name": "Capcom vs snk 2",
            "characters": [],
            "char_type": [],
            "accent_colour": "",
            "logo_url": "",
            "wiki_url": []
        }
    
    
    #print(getMoveData("Korone Inugami", "Normal", populateGameData(handleSearch(game_data))))
    print(populateGameData(handleSearch(game_data)))
    #print(getMoveData(game_data["characters"][2],game_data["char_type"][0],game_data))