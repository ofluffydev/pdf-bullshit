import csv
import re

INPUT = "extracted_items.csv"
OUTPUT = "extracted_items_fixed.csv"

# Regexes to find weight and size tokens in raw text
WEIGHT_RE = re.compile(r"(\d+(?:[.,]\d+)?\s?(?:kg|kgs|g|kgs|lb|lbs|oz|ml|mL|l|L|克|千克|斤|磅|盎司|毫升|升))\b", re.IGNORECASE)
SIZE_RE = re.compile(r"(\d+(?:[\*xX×]\d+(?:[\*xX×]\d+)?)\s?(?:cm|mm|厘米|毫米)?)", re.IGNORECASE)
# Fallback numeric weight like '7KG' without space
WEIGHT_COMPACT_RE = re.compile(r"(\d+(?:[.,]\d+)?)(kg|g|kgs|lb|lbs|oz|ml|mL|l|L|克|千克|斤|磅|盎司|毫升|升)\b", re.IGNORECASE)


def normalize_space(s):
    return " ".join(s.split()) if s else s


def find_weight_and_size(raw):
    if not raw:
        return None, None
    text = normalize_space(raw)
    # Try weight regex
    m = WEIGHT_RE.search(text)
    weight = None
    size = None
    if m:
        weight = m.group(1)
    else:
        m2 = WEIGHT_COMPACT_RE.search(text)
        if m2:
            weight = m2.group(1) + m2.group(2)
    # Try size regex
    s = SIZE_RE.search(text)
    if s:
        size = s.group(1)
    return weight, size


def is_valid_weight_field(val: str) -> bool:
    """Return True if the existing Weight field looks valid (contains a unit)."""
    if not val:
        return False
    return bool(re.search(r"\d+(?:[.,]\d+)?\s*(kg|kgs|g|lb|lbs|oz|ml|mL|l|L|克|千克|斤|磅|盎司|毫升|升)", val, re.IGNORECASE))


def is_valid_size_field(val: str) -> bool:
    if not val:
        return False
    return bool(re.search(r"[\*xX×].*|cm|mm|厘米|毫米", val, re.IGNORECASE))


if __name__ == "__main__":
    updated = 0
    total = 0
    rows = []
    with open(INPUT, newline="", encoding="utf-8") as inf:
        rdr = csv.DictReader(inf)
        fieldnames = rdr.fieldnames
        for r in rdr:
            total += 1
            orig_weight = r.get("Weight", "")
            orig_size = r.get("Size", "")
            raw = r.get("Raw Cell", "")
            filled = False
            # Only overwrite if existing field is empty or clearly invalid (no unit or nonsense)
            need_weight = not is_valid_weight_field(orig_weight)
            need_size = not is_valid_size_field(orig_size)
            if need_weight or need_size:
                w, s = find_weight_and_size(raw)
                # Only accept a discovered weight if it contains a unit (WEIGHT_RE ensures that)
                if w and need_weight:
                    r["Weight"] = w
                    filled = True
                if s and need_size:
                    r["Size"] = s
                    filled = True
            if filled:
                updated += 1
            rows.append(r)

    with open(OUTPUT, "w", newline="", encoding="utf-8") as outf:
        # Second pass: clear obviously-invalid weight/size values (numeric-only, missing units)
        for r in rows:
            raw = r.get("Raw Cell", "")
            # If weight field is not valid, try to recover; otherwise clear it to avoid misleading values
            if not is_valid_weight_field(r.get("Weight", "")):
                w, s = find_weight_and_size(raw)
                if w:
                    r["Weight"] = w
                else:
                    r["Weight"] = ""
            # If size field is not valid, try to recover; otherwise clear
            if not is_valid_size_field(r.get("Size", "")):
                w, s = find_weight_and_size(raw)
                if s:
                    r["Size"] = s
                else:
                    r["Size"] = ""

        wtr = csv.DictWriter(outf, fieldnames=fieldnames)
        wtr.writeheader()
        for r in rows:
            wtr.writerow(r)

    print(f"Processed {total} rows, filled weight/size on {updated} rows. Output written to {OUTPUT}")
