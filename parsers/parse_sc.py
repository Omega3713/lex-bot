from parsers.tools.sc_tools import *
from constants import SUPERCOMBO_HEADER_MAP

def parse_supercombo_box(soup: BeautifulSoup, base_url: str) -> dict:
    """Parses SuperCombo 'movedata-box' cards (HFTF, VSav, MvC, etc.), expanding inline A=/B=/C= rows."""
    moves_data = {}

    move_boxes = soup.find_all("div", class_="movedata-box")
    if not move_boxes:
        return {}

    for box in move_boxes:
        icons_col = box.find("div", class_="movedata-iconscol")
        data_col = box.find("div", class_="movedata-datacol")
        if not icons_col or not data_col:
            continue

        # 1. Extract move title & base input from <big> / <small>
        big_tag = icons_col.find("big")
        if not big_tag:
            continue

        big_lines = extract_text_with_inputs(big_tag).splitlines()
        move_title = big_lines[0] if big_lines else ""
        if not move_title:
            continue

        base_input = ""
        condition_note = ""
        for small_tag in icons_col.find_all("small"):
            parent_classes = small_tag.parent.get("class") or []
            if "caption" not in parent_classes:
                s_lines = extract_text_with_inputs(small_tag).splitlines()
                if s_lines:
                    base_input = s_lines[0]
                    if len(s_lines) > 1:
                        condition_note = " ".join(s_lines[1:])
                    break

        if not base_input:
            base_input = move_title

        # 2. Extract sprites & captions via parse_tools
        all_images, caption_to_img = extract_sprites(icons_col, base_url, min_size=35)

        # 3. Parse main 'movedata-datatable'
        main_table = data_col.find("table", class_="movedata-datatable")
        if not main_table:
            continue

        tbody = main_table.find("tbody") or main_table
        rows = tbody.find_all("tr", recursive=False)

        active_headers = []
        raw_stats = {}
        notes_list = [condition_note] if condition_note else []

        for tr in rows:
            if tr.find_parent("table") != main_table:
                continue

            cells = tr.find_all(["th", "td"], recursive=False)
            if not cells:
                continue

            # Header row
            header_texts = [" ".join(c.get_text(" ", strip=True).split()) for c in cells]
            if any(t.lower() in {"startup", "damage", "base damage", "guard"} for t in header_texts):
                active_headers = header_texts
                continue

            # Stat value row (preserve '\n' inside each cell so 'A=11\nB=15\nC=23' stays split)
            if active_headers:
                multiline_vals = ["\n".join(c.stripped_strings) for c in cells]
                for h, v in zip(active_headers, multiline_vals):
                    mapped = SUPERCOMBO_HEADER_MAP.get(h.lower(), h)
                    if mapped:
                        raw_stats[mapped] = v
                active_headers = []
                continue

            # Notes + Nested 'Additional Info' collapsible table
            for el in tr.find_all(["li", "p"]):
                if el.get_text(strip=True) and not el.find_parent("table", class_="mw-collapsible"):
                    txt = extract_text_with_inputs(el)
                    if txt:
                        notes_list.append(txt)

            extra_table = tr.find("table", class_="mw-collapsible")
            if extra_table:
                extra_rows = extra_table.find_all("tr")
                for i in range(0, len(extra_rows) - 1, 2):
                    ex_hdrs = [
                        " ".join(th.get_text(" ", strip=True).split())
                        for th in extra_rows[i].find_all(["th", "td"])
                    ]
                    ex_vals = ["\n".join(td.stripped_strings) for td in extra_rows[i + 1].find_all(["td", "th"])]
                    for h, v in zip(ex_hdrs, ex_vals):
                        mapped = SUPERCOMBO_HEADER_MAP.get(h.lower(), h)
                        if mapped:
                            raw_stats[mapped] = v

        if not raw_stats:
            continue

        # 4. Expand inline 'A=/B=/C=' rows into individual move entries (e.g., s.214A, s.214B, s.214C)
        combined_notes = "\n".join(notes_list).strip()
        expanded_variants = expand_inline_variants(raw_stats)

        for var_label, var_stats in expanded_variants.items():
            final_key, alt_in = split_primary_and_alt_input(base_input, var_label)
            ordered_imgs = list(all_images)

            norm_var = re.sub(r"[^a-z0-9]", "", var_label.lower())
            matched_img = caption_to_img.get(norm_var)
            if matched_img and matched_img in ordered_imgs:
                ordered_imgs.remove(matched_img)
                ordered_imgs.insert(0, matched_img)

            entry = {
                "Name": move_title,
                "image_urls": ordered_imgs,
                **var_stats,
            }
            if alt_in:
                entry["Alt Input"] = alt_in
            if combined_notes:
                entry["notes"] = combined_notes

            unique_key = final_key
            counter = 2
            while unique_key in moves_data:
                unique_key = f"{final_key} (Alt.{f' {counter}' if counter > 2 else ''})"
                counter += 1

            moves_data[unique_key] = entry

    return moves_data