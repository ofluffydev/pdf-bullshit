



import pdfplumber
import os
import csv
import re

pdf_folder = "in"
pdf_files = [f for f in os.listdir(pdf_folder) if f.endswith(".pdf")]

output_csv = "extracted_items.csv"



# Regex patterns for item extraction
## Match numbers like NO.001, NO.004(2-2A), NO.001-1; avoid capturing trailing title text
number_pattern = re.compile(r"NO\.\d+(?:\([^)]+\)|-[\dA-Za-z]+)?")
# Support USD, $, RMB prices
# allow optional colon or no space after currency (e.g. "RMB:145.00" or "USD150.00")
price_pattern = re.compile(r"(USD[:\s]?\d+[\.\d]*|\$[:\s]?\d+[\.\d]*|RMB[:\s]?\d+[\.\d]*)")
# Weight: e.g. 7.5kg, 7KG, 500ml, 0.5L, Weight: 7.5kg
weight_pattern = re.compile(r"(Weight:?\s*)?(\d+(\.\d+)?)(\s?(kg|g|lb|lbs|oz|ml|mL|l|L|克|千克|斤|磅|盎司|毫升|升))?", re.IGNORECASE)
# Size: e.g. Size:43*40*10cm, 39*26*9cm or 43x40x10
size_pattern = re.compile(r"(Size:?\s*)?(\d+[\*xX×]\d+(?:[\*xX×]\d+)?)(cm|mm|厘米|毫米)?", re.IGNORECASE)
# General weight/size token matcher (many units) — case-insensitive to catch varied forms
weight_size_pattern = re.compile(r"(\d+(\.\d+)?\s?(KG|kg|g|cm|mm|pcs|PC|SET|set|Set|箱|套|只|个|份|组|台|件|米|厘米|毫米|公斤|克|千克|斤|两|磅|盎司|英寸|寸|码|平方|立方|毫升|升|毫克|mL|ml|L|l|kg|lb|lbs|oz|/PC|/SET|/组|/台|/件|/只|/个|/份|/箱|/套|/米|/厘米|/毫米|/公斤|/克|/千克|/斤|/两|/磅|/盎司|/英寸|/寸|/码|/平方|/立方|/毫升|/升|/毫克)?)", re.IGNORECASE)

# Flexible rescue regex to find common currency formats embedded in messy cells
rescue_price_pattern = re.compile(r"\b(USD|US\$|\$|RMB|CNY)[:\s\-]*([0-9]{1,3}(?:[,0-9]*)(?:\.\d+)?)\b", re.IGNORECASE)

def rescue_price_from_raw(raw):
    """Attempt to extract a currency + amount from a raw cell string.
    Returns a normalized price string like 'USD 123.45' or None.
    """
    if not raw:
        return None
    text = " ".join(str(raw).split())
    m = rescue_price_pattern.search(text)
    if m:
        cur = m.group(1).upper()
        amt = m.group(2).replace(',', '')
        if cur in ("US$", "$"):
            cur = "USD"
        if cur == "CNY":
            cur = "RMB"
        return f"{cur} {amt}"
    # Token present but amount possibly on another nearby chunk
    toks = ["USD", "RMB", "$", "CNY", "US$"]
    for tok in toks:
        if tok.lower() in text.lower():
            parts = re.split(re.escape(tok), text, flags=re.IGNORECASE)
            if len(parts) >= 2:
                after = parts[1]
                mnum = re.search(r"[0-9]{1,3}(?:[,0-9]*)(?:\.\d+)?", after)
                if mnum:
                    amt = mnum.group(0).replace(',', '')
                    cur = tok.upper()
                    if cur in ("US$", "$"):
                        cur = "USD"
                    if cur == "CNY":
                        cur = "RMB"
                    return f"{cur} {amt}"
    # Look for '700RMB' style
    m2 = re.search(r"([0-9]{1,3}(?:[,0-9]*)(?:\.\d+)?)(?:\s*)(RMB|USD|CNY)\b", text, re.IGNORECASE)
    if m2:
        amt = m2.group(1).replace(',', '')
        cur = m2.group(2).upper()
        if cur == "CNY":
            cur = "RMB"
        return f"{cur} {amt}"
    return None


def split_into_item_segments(text):
    """Split a joined row/text into segments each starting with a Number token (NO.xxx).
    This prevents prices/titles from bleeding between items when a table row or cell contains
    multiple items concatenated together.
    Returns list of text segments (each begins with a NO. match) or [text] if no matches found.
    """
    if not text:
        return []
    s = str(text)
    matches = list(number_pattern.finditer(s))
    if not matches:
        return [s]
    segments = []
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx+1].start() if idx+1 < len(matches) else len(s)
        seg = s[start:end].strip()
        if seg:
            segments.append(seg)
    return segments

def extract_items_from_cell(cell, page_num=None, table_idx=None):
    if not cell:
        return []
    items = []
    lines = [l.strip() for l in cell.split("\n") if l.strip()]
    i = 0
    while i < len(lines):
        number_match = number_pattern.match(lines[i])
        if number_match:
            number = number_match.group().strip()
            # Look at remainder of the same line first (may contain title and price)
            remainder = lines[i][number_match.end():].strip()
            title = ""
            price = ""
            details_line = ""
            weight = ""
            size = ""
            # If remainder contains a price, extract title and price from it
            if remainder:
                pm = price_pattern.search(remainder)
                if pm:
                    title = remainder[:pm.start()].strip()
                    price = pm.group().strip()
                    details_line = remainder[pm.end():].strip()
                    # advance to next line
                    i += 1
                else:
                    # no price in remainder, treat remainder as start of title and continue to next lines
                    title_lines = [remainder]
                    i += 1
                    while i < len(lines) and not price_pattern.search(lines[i]):
                        title_lines.append(lines[i])
                        i += 1
                    title = " ".join(title_lines).strip()
                    # now try to find price in current line
                    if i < len(lines):
                        pm2 = price_pattern.search(lines[i])
                        if pm2:
                            price = pm2.group().strip()
                            details_line = lines[i][pm2.end():].strip()
                            i += 1
                        else:
                            # Handle case where currency token and amount are split across lines,
                            # e.g. line: 'USD' and next line: '30.00'
                            if any(tok in lines[i] for tok in ("USD", "RMB", "$", "usd", "rmb")) and i+1 < len(lines):
                                mnum = re.search(r"\d+[\.\d]*", lines[i+1])
                                if mnum:
                                    # construct price like 'USD 30.00' using token found
                                    token = None
                                    for tok in ("USD", "RMB", "$", "usd", "rmb"):
                                        if tok in lines[i]:
                                            token = tok.upper() if tok.isalpha() else tok
                                            break
                                    price = f"{token} {mnum.group()}" if token else mnum.group()
                                    details_line = lines[i+1][mnum.end():].strip()
                                    i += 2
            else:
                # remainder empty; collect following lines for title until price
                title_lines = []
                i += 1
                while i < len(lines) and not price_pattern.search(lines[i]):
                    title_lines.append(lines[i])
                    i += 1
                title = " ".join(title_lines).strip()
                if i < len(lines):
                    pm3 = price_pattern.search(lines[i])
                    if pm3:
                        price = pm3.group().strip()
                        details_line = lines[i][pm3.end():].strip()
                        i += 1
                    else:
                        # check for currency token on this line with amount on next
                        if any(tok in lines[i] for tok in ("USD", "RMB", "$", "usd", "rmb")) and i+1 < len(lines):
                            mnum = re.search(r"\d+[\.\d]*", lines[i+1])
                            if mnum:
                                token = None
                                for tok in ("USD", "RMB", "$", "usd", "rmb"):
                                    if tok in lines[i]:
                                        token = tok.upper() if tok.isalpha() else tok
                                        break
                                price = f"{token} {mnum.group()}" if token else mnum.group()
                                details_line = lines[i+1][mnum.end():].strip()
                                i += 2
            # If still no price found, try heuristic: look for a standalone numeric amount like 30.00 in any following lines
            if not price:
                # search lines starting from current i (or entire lines list) for a pattern like 123.45
                for look_line in reversed(lines[:i+3] if i+3 <= len(lines) else lines):
                    m_price_only = re.search(r"\d+\.\d{2}\b", look_line)
                    if m_price_only:
                        price = m_price_only.group()
                        # details_line remains whatever we have
                        break

            # Clean up title if it contains price tokens
            title = re.sub(price_pattern, "", title).strip()

            # Try to extract weight/size from any nearby text (title, details_line, or the full cell)
            combined_search = " ".join(filter(None, [title, details_line, cell]))
            # Prefer a general weight/size token match first
            wsm = weight_size_pattern.search(combined_search)
            if wsm:
                # If the matched token contains recognizable size units (cm/mm or dimension separator), treat as size
                token = wsm.group(0)
                if re.search(r"[\*xX×]", token) or re.search(r"cm|mm|厘米|毫米", token, re.IGNORECASE):
                    size = token
                else:
                    weight = token
                # remove the matched token from the title if it was embedded there
                title = re.sub(re.escape(token), "", title).strip()
            else:
                # fallback: look separately for weight and size
                wm = weight_pattern.search(combined_search)
                if wm:
                    weight = wm.group(0)
                    # remove from title
                    title = re.sub(re.escape(wm.group(0)), "", title).strip()
                sm = size_pattern.search(combined_search)
                if sm:
                    size = sm.group(0)
                    title = re.sub(re.escape(sm.group(0)), "", title).strip()
            # skip placeholder entries (待添加, 空出, 已改为, 移至)
            if (not price) and ("待添加" in number or "待添加" in title or "空出" in number or "已改为" in title or "移至" in title):
                # return as missing (will be logged) but don't write to main CSV
                items.append((number, title, None, weight, size, cell))
            else:
                items.append((number, title, price if price else None, weight, size, cell))
        else:
            i += 1
    return items

with open(output_csv, "w", newline="", encoding="utf-8") as csvfile:
    writer = csv.writer(csvfile)
    writer.writerow(["Number", "Title", "Price", "Weight", "Size", "Page", "Table Index", "Raw Cell"])
    errors = []
    written_keys = set()  # track (number, price) to avoid duplicates
    for pdf_file in pdf_files:
        pdf_path = os.path.join(pdf_folder, pdf_file)
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                tables = page.extract_tables()
                for t_idx, table in enumerate(tables):
                    for row in table:
                        # join all non-empty cells in the row to handle cases where number, title and price are in separate columns
                        joined_cell = "\n".join([c for c in row if c])
                        if not joined_cell.strip():
                            continue
                        # Split the joined row into per-item segments so adjacent items don't bleed into each other's title/price
                        segments = split_into_item_segments(joined_cell)
                        items = []
                        for seg in segments:
                            seg_items = extract_items_from_cell(seg, page_num=page_num+1, table_idx=t_idx+1)
                            if seg_items:
                                items.extend(seg_items)
                            else:
                                # If extractor couldn't parse the segment but we can rescue a price and a number, write a rescued row
                                num_m = number_pattern.search(seg)
                                price_rescued = rescue_price_from_raw(seg)
                                if num_m and price_rescued:
                                    num_norm_m = number_pattern.search(num_m.group())
                                    num_norm = num_norm_m.group() if num_norm_m else num_m.group()
                                    price_norm = rescue_price_from_raw(seg) or price_rescued
                                    norm_title = " ".join(re.sub(number_pattern, "", seg).replace(price_rescued, "").split())[:200]
                                    norm_raw = " ".join(str(seg).split())
                                    key = (num_norm, price_norm)
                                    if key not in written_keys:
                                        writer.writerow([num_norm, norm_title, price_norm, "", "", page_num+1, t_idx+1, norm_raw])
                                        written_keys.add(key)
                        # Process any items parsed from the joined row (now per-segment)
                        for number, title, price, weight, size, raw_cell in items:
                            # If prior parsing didn't find a price, attempt to rescue it from the raw cell
                            if not price:
                                rescued = rescue_price_from_raw(raw_cell)
                                if rescued:
                                    price = rescued
                                else:
                                    # Treat missing-price entries as extra data to inspect later
                                    errors.append({
                                        "Number": number,
                                        "Title": title,
                                        "Page": page_num+1,
                                        "Table": t_idx+1,
                                        "Raw Cell": raw_cell,
                                    })
                                    # skip writing this entry to the main CSV
                                    continue

                            # Normalize raw text and number/price
                            norm_raw = " ".join(str(raw_cell).split())
                            # normalize number: prefer a strict match of number_pattern within the number field or raw
                            num_search_src = number if number else norm_raw
                            num_m = number_pattern.search(str(num_search_src))
                            num_norm = num_m.group() if num_m else (number or "")
                            # normalize price: prefer normalization from the explicit `price` if present,
                            # otherwise attempt to rescue from the raw cell
                            if price:
                                p_resc = rescue_price_from_raw(str(price))
                                price_norm = p_resc or str(price)
                            else:
                                price_norm = rescue_price_from_raw(norm_raw) or ""

                            # Normalize fields: replace newlines with spaces to avoid CSV row breaks
                            norm_title = " ".join(str(title).split()) if title else ""
                            norm_weight = " ".join(str(weight).split()) if weight else ""
                            norm_size = " ".join(str(size).split()) if size else ""

                            # If title is empty but price present, attempt fallback extraction from raw_cell
                            if not norm_title:
                                raw = norm_raw
                                # find number and price positions
                                try:
                                    num_idx = raw.find(num_norm) if num_norm else -1
                                    price_idx = -1
                                    # find first occurrence of the price string
                                    if price_norm and isinstance(price_norm, str):
                                        price_idx = raw.find(price_norm)
                                    if num_idx != -1 and price_idx != -1 and price_idx > num_idx:
                                        norm_title = " ".join(raw[num_idx+len(num_norm):price_idx].split())
                                    else:
                                        # fallback to raw cell truncated
                                        norm_title = " ".join(raw.split()[:6])
                                except Exception:
                                    norm_title = ""

                            writer.writerow([num_norm, norm_title, price_norm, norm_weight, norm_size, page_num+1, t_idx+1, norm_raw])

    # Write extra-data file for items missing prices (these are considered non-items / noise)
    if errors:
        extra_path = "extra_data.csv"
        with open(extra_path, "w", newline="", encoding="utf-8") as errf:
            err_writer = csv.writer(errf)
            err_writer.writerow(["Number", "Title", "Page", "Table", "Raw Cell"])
            for e in errors:
                err_writer.writerow([e["Number"], e["Title"], e["Page"], e["Table"], e["Raw Cell"]])
        print(f"Extraction completed. {len(errors)} extra-data rows written to {extra_path}")
    else:
        print("Extraction completed with no extra-data rows.")
