from parsers.tools.parse_tools import *

def parse_dustloop_cargo(soup: BeautifulSoup, base_url: str) -> dict:
    """Strategy 1: Dustloop Cargo tables (table.display + data-mw-details)."""
    moves_data = {}
    fd_tables = soup.find_all("table", attrs={"class": "display"})
    if not fd_tables:
        return {}

    for table in fd_tables:
        header_row = table.find("tr")
        if not header_row:
            continue
        headers = [col.get_text(strip=True) for col in header_row.find_all("th")]

        tbody = table.find("tbody")
        if not tbody:
            continue

        for move_row in tbody.find_all("tr"):
            cols = move_row.find_all("td")
            if len(cols) < 3:
                continue

            move_details = [col.get_text(strip=True) for col in cols]
            move_input = move_details[1]
            if not move_input:
                continue

            moves_data[move_input] = dict(zip(headers[2:], move_details[2:]))

            extra_html = move_row.get("data-mw-details") or move_row.get("data-details")
            if extra_html:
                details_soup = BeautifulSoup(extra_html, "html.parser")
                for d_row in details_soup.find_all("tr"):
                    n_cols = d_row.find_all("td")
                    if len(n_cols) >= 2 and "notes" in n_cols[0].get_text(strip=True).lower():
                        note_text = n_cols[1].get_text(strip=True)
                        if note_text:
                            moves_data[move_input]["notes"] = note_text

                move_images = details_soup.find_all("img")
                #print("move images:", move_images)
                moves_data[move_input]["image_urls"] = extract_sprites(move_images, base_url)

    return moves_data