from parsers.tools.mz_tools import *

def parse_mizuumi_mbaacc(soup: BeautifulSoup, base_url: str) -> dict:
    """Parses Mizuumi MBAACC outer move tables where variants are stacked rows inside one nested table."""
    moves_data = {}

    for outer_table in soup.find_all("table", class_="wikitable"):
        nested_tables = outer_table.find_all("table", class_="wikitable")
        if not nested_tables:
            continue

        has_frame_chart = bool(outer_table.find("div", class_="frameChart"))
        header_texts = {th.get_text(strip=True).lower() for th in outer_table.find_all("th")}
        if not has_frame_chart and not header_texts.intersection({"damage", "startup", "first active"}):
            continue

        left_th = outer_table.find("th", recursive=False) or outer_table.find("th")
        if not left_th:
            continue

        small_tag = left_th.find("small")
        anchor = left_th.find("a", href=re.compile(r"^#"))
        big_tag = left_th.find("big")
        
        move_title = ""
        if big_tag:
            big_lines = extract_mz_text(big_tag).splitlines()
            move_title = big_lines[0] if big_lines else ""

        base_input = ""
        if small_tag:
            parent_classes = small_tag.parent.get("class") or []
            if "caption" not in parent_classes:
                small_lines = extract_mz_text(small_tag).splitlines()
                if small_lines:
                    base_input = small_lines[0]

        if not base_input:
            if anchor:
                base_input = anchor["href"].lstrip("#").replace("_", " ").strip()
            else:
                base_input = move_title

        if not base_input:
            continue
        if not move_title:
            move_title = base_input

        # Extract hitbox images & normalized <figcaption> labels
        all_images = []
        caption_to_img = {}
        for fig in left_th.find_all("figure"):
            img = fig.find("img")
            if not img:
                continue
            raw_src = img["srcset"].split(",")[-1].strip().split()[0] if img.get("srcset") else img.get("src", "")
            if not raw_src:
                continue

            full_url = urljoin(base_url, raw_src)
            all_images.append(full_url)

            cap = fig.find("figcaption")
            cap_text = cap.get_text(strip=True) if cap else ""
            if cap_text:
                norm_cap = re.sub(r"[^a-z0-9]", "", cap_text.lower())
                if norm_cap:
                    caption_to_img[norm_cap] = full_url

        pending_note_entries = []

        for sub_table in nested_tables:
            """if not sub_table.find("div", class_="frameChart"):
                continue"""

            rows = sub_table.find_all("tr", recursive=False)
            if not rows and sub_table.find("tbody"):
                rows = sub_table.find("tbody").find_all("tr", recursive=False)

            current_entry = None
            current_key = None
            active_headers = []
            version_headers = []

            def finalize_variant(entry: dict, key: str):
                if not entry or not key or len(entry) <= 2:
                    return
                if "notes" in entry:
                    for prev in pending_note_entries:
                        prev["notes"] = entry["notes"]
                    pending_note_entries.clear()
                else:
                    pending_note_entries.append(entry)

                final_key = key
                counter = 2
                while final_key in moves_data:
                    final_key = f"{key} (Alt.{f' {counter}' if counter > 2 else ''})"
                    counter += 1
                moves_data[final_key] = entry

            def start_entry(variant_label: str) -> dict:
                ordered_images = list(all_images)
                norm_var = re.sub(r"[^a-z0-9]", "", variant_label.lower())
                matched_img = caption_to_img.get(norm_var)
                if matched_img and matched_img in ordered_images:
                    ordered_images.remove(matched_img)
                    ordered_images.insert(0, matched_img)

                return {
                    "Name": move_title,
                    "image_urls": ordered_images,
                }

            for tr in rows:
                cells = tr.find_all(["th", "td"], recursive=False)
                if not cells:
                    continue

                cell_texts = [" ".join(c.get_text(" ", strip=True).split()) for c in cells]

                # 1. Header row containing "Damage"
                if any(t.lower() == "damage" for t in cell_texts):
                    finalize_variant(current_entry, current_key)
                    current_entry = None
                    current_key = None

                    first_col = cell_texts[0].lower()

                    # Style A (Akatsuki): "Version | Damage | Guard | Startup | Adv Hit | Adv Block"
                    if first_col in {"version", "variant"}:
                        version_headers = cell_texts[1:]
                        active_headers = []
                    # Style B (MBAACC): rowspan="4" variant header or single-move header
                    else:
                        version_headers = []
                        if cells[0].has_attr("rowspan") or first_col not in MIZUUMI_HEADER_MAP:
                            variant_label = cell_texts[0]
                            active_headers = cell_texts[1:]
                        else:
                            variant_label = ""
                            active_headers = cell_texts

                        current_key, alt_in = split_primary_and_alt_input(base_input, variant_label)
                        current_entry = start_entry(variant_label)
                        if alt_in:
                            current_entry["Alt Input"] = alt_in
                    continue

                # 2. Secondary header row in MBAACC ("First Active", "Active", "Recovery", etc.)
                if any(t.lower() in MIZUUMI_HEADER_MAP for t in cell_texts):
                    active_headers = cell_texts
                    continue

                # 3. FrameChart row (MBAACC Total frames)
                total_span = tr.find("span", class_="frame-data-total-value")
                if total_span and current_entry is not None:
                    current_entry["Total"] = total_span.get_text(strip=True)
                    active_headers = []
                    continue

                # 4A. Consecutive Version value row (Akatsuki: "A | 1000~ | High/Low | 10 | -8 | -12")
                if version_headers and len(cell_texts) >= len(version_headers) + 1:
                    finalize_variant(current_entry, current_key)

                    variant_label = cell_texts[0]
                    val_cells = cell_texts[1:]
                    current_key, alt_in = split_primary_and_alt_input(base_input, variant_label)
                    current_entry = start_entry(variant_label)
                    if alt_in:
                        current_entry["Alt Input"] = alt_in

                    for h, v in zip(version_headers, val_cells):
                        norm_h = h.lower()
                        if norm_h in MIZUUMI_HEADER_MAP:
                            current_entry[MIZUUMI_HEADER_MAP[norm_h]] = v
                    continue

                if current_entry is None:
                    continue

                # 4B. Value row matching preceding MBAACC header row
                if active_headers:
                    for h, v in zip(active_headers, cell_texts):
                        norm_h = h.lower()
                        if norm_h in MIZUUMI_HEADER_MAP:
                            current_entry[MIZUUMI_HEADER_MAP[norm_h]] = v
                    active_headers = []
                    continue

                # 5. Notes row (<p> and/or <li> bullet points)
                note_parts = [
                    extract_mz_text(el)
                    for el in tr.find_all(["p", "li"])
                    if el.get_text(strip=True)
                ]
                if note_parts:
                    existing = current_entry.get("notes", "")
                    new_text = "\n".join(note_parts)
                    current_entry["notes"] = f"{existing}\n{new_text}".strip() if existing else new_text

            finalize_variant(current_entry, current_key)

    return moves_data

def parse_mizuumi_mbtl(soup: BeautifulSoup, base_url: str) -> dict:

    moves_data = {}
    for data_table in soup.find_all("div", class_="movedata-container"):
        if not data_table:
            continue
        
        image_container = data_table.find("div", class_="movedata-flex-image-container")
        if not image_container:
            continue

        data_container = data_table.find("div", class_="movedata-flex-information")
        if not data_container:
            continue

        big_tag = image_container.find("big")
        move_title = big_tag.get_text(strip=True)

        all_images = []
        for img in image_container.find_all("img"):
            # 1. Skip tiny button/motion icons by dimension
            w = img.get("width")
            h = img.get("height")
            if (w and str(w).isdigit() and int(w) < 25) or (h and str(h).isdigit() and int(h) < 25):
                continue

            raw_src = img["srcset"].split(",")[-1].strip().split()[0] if img.get("srcset") else img.get("src", "")
            if not raw_src:
                continue

            full_url = urljoin(base_url, raw_src)
            if full_url not in all_images:
                all_images.append(full_url)

        framedata_blocks = data_container.find_all("div", class_="movedata-flex-framedata")

        for fd_block in framedata_blocks:
            # Extract move input (e.g., "jC" or "j[C]")
            mid_name = fd_block.find("div", class_="movedata-flex-framedata-name-item-middle")
            move_input = mid_name.get_text(strip=True) if mid_name else ""
            if not move_input:
                continue

            entry = {
                "Name": move_input,
                "image_urls": all_images,
            }

            # Pair header rows with the value rows directly below each
            table = fd_block.find("table", class_="movedata-flex-framedata-table")
            if table:
                rows = table.find_all("tr")
                for i in range(0, len(rows) - 1, 2):
                    headers = [" ".join(th.get_text(" ", strip=True).split()) for th in rows[i].find_all(["th", "td"])]
                    values = [" ".join(td.get_text(" ", strip=True).split()) for td in rows[i + 1].find_all(["td", "th"])]

                    for h, v in zip(headers, values):
                        clean_key = MIZUUMI_HEADER_MAP.get(h.lower(), h)
                        if clean_key:
                            entry[clean_key] = v

            # 3. Collect sibling <ul> and <p> notes immediately following this fd_block
            # Stop as soon as we hit the next 'movedata-flex-framedata' block
            note_lines = []
            curr = fd_block.find_next_sibling()
            while curr and "movedata-flex-framedata" not in (curr.get("class") or []):
                if curr.name in {"ul", "ol"}:
                    for li in curr.find_all("li"):
                        txt = extract_mz_text(li)
                        if txt:
                            note_lines.append(f"• {txt}")
                elif curr.name == "p":
                    txt = extract_mz_text(curr)
                    if txt:
                        note_lines.append(txt)
                curr = curr.find_next_sibling()

            if note_lines:
                entry["notes"] = "\n".join(note_lines)

            if len(entry) > 2:
                moves_data[move_input] = entry

    return moves_data

