import csv
import re
import pdfplumber
import os

PDF = 'in/cr tools and spare parts 2025.7 (5)-2.pdf'
EXTRA = 'extra_data.csv'
EXTRACTED = 'extracted_items.csv'
OUT_EXTRA = 'extra_data_remaining.csv'

# reuse a resilient price rescue regex
rescue_price_pattern = re.compile(r"\b(USD|US\$|\$|RMB|CNY)[:\s\-]*([0-9]{1,3}(?:[,0-9]*)(?:\.\d+)?)\b", re.IGNORECASE)

def rescue_price_from_text(text):
    if not text:
        return None
    t = " ".join(str(text).split())
    m = rescue_price_pattern.search(t)
    if m:
        cur = m.group(1).upper()
        amt = m.group(2).replace(',', '')
        if cur in ('US$', '$'):
            cur = 'USD'
        if cur == 'CNY':
            cur = 'RMB'
        return f"{cur} {amt}"
    # number before currency like '700RMB'
    m2 = re.search(r"([0-9]{1,3}(?:[,0-9]*)(?:\.\d+)?)(?:\s*)(RMB|USD|CNY)\b", t, re.IGNORECASE)
    if m2:
        amt = m2.group(1).replace(',', '')
        cur = m2.group(2).upper()
        if cur == 'CNY':
            cur = 'RMB'
        return f"{cur} {amt}"
    # fallback: any standalone number with 2 decimals
    m3 = re.search(r"\b([0-9]{1,3}(?:[,0-9]*)(?:\.\d{2}))\b", t)
    if m3:
        return m3.group(1)
    return None

# load extra rows
extras = []
with open(EXTRA, newline='', encoding='utf-8') as f:
    r = csv.DictReader(f)
    for row in r:
        extras.append(row)

if not extras:
    print('No extra rows to process.')
    raise SystemExit(0)

# prepare to append rescued rows to extracted_items.csv
# read header to confirm format
with open(EXTRACTED, newline='', encoding='utf-8') as f:
    rdr = csv.reader(f)
    header = next(rdr)

rescue_results = []
remaining = []

with pdfplumber.open(PDF) as pdf:
    for ex in extras:
        page_num = int(ex.get('Page') or 0)
        number = ex.get('Number')
        title = ex.get('Title')
        raw = ex.get('Raw Cell')
        rescued_price = None
        if page_num <= 0 or page_num > len(pdf.pages):
            remaining.append({**ex, 'Reason': 'bad_page'})
            continue
        page = pdf.pages[page_num-1]
        # try: find words matching number to get position
        words = page.extract_words()
        # normalize token to compare
        def norm(s):
            return re.sub(r"[^0-9A-Za-z\.\-()]+", '', (s or '')).upper()
        target = norm(number)
        candidate_positions = []
        for w in words:
            t = norm(w.get('text'))
            if target and t.startswith(target):
                candidate_positions.append(w)
        # pick first candidate's doctop if available
        doc_y = None
        if candidate_positions:
            doc_y = candidate_positions[0].get('doctop')
        # collect any price-looking words on the page with their doctop
        price_candidates = []
        # also check page.extract_text() chunks
        page_text = page.extract_text() or ''
        # naive scan for currency tokens in page text
        if page_text:
            for m in rescue_price_pattern.finditer(page_text):
                # estimate doctop by searching words near the match
                token = m.group(0)
                # find a word with that token
                for w in words:
                    if token.strip().split()[0].upper() in (w.get('text') or '').upper():
                        price_candidates.append({'text': token, 'doctop': w.get('doctop')})
                        break
                else:
                    price_candidates.append({'text': token, 'doctop': None})
        # also search words for numeric tokens (like '700.00' or '700RMB' attached)
        for w in words:
            txt = w.get('text') or ''
            p = rescue_price_from_text(txt)
            if p:
                price_candidates.append({'text': p, 'doctop': w.get('doctop')})
        # deduplicate candidates
        seen = set()
        dedup = []
        for pc in price_candidates:
            k = (pc['text'], pc['doctop'])
            if k in seen:
                continue
            seen.add(k)
            dedup.append(pc)
        price_candidates = dedup

        # if any candidate with doctop, pick the one nearest to doc_y
        if price_candidates:
            if doc_y is not None:
                best = None
                best_dist = None
                for pc in price_candidates:
                    if pc['doctop'] is None:
                        continue
                    dist = abs(pc['doctop'] - doc_y)
                    if best is None or dist < best_dist:
                        best = pc
                        best_dist = dist
                if best:
                    rescued_price = best['text']
            # otherwise pick the first one (page-level fallback)
            if not rescued_price:
                rescued_price = price_candidates[0]['text']
        # If still no price, try searching neighboring pages (±1)
        if not rescued_price:
            for neighbor in (page_num-1, page_num+1):
                if neighbor < 1 or neighbor > len(pdf.pages):
                    continue
                p2 = pdf.pages[neighbor-1]
                pt = p2.extract_text() or ''
                m = rescue_price_pattern.search(pt)
                if m:
                    rescued_price = m.group(0)
                    break
        if rescued_price:
            # normalize rescued price (if it's like 'USD 123' or just '123')
            rp = rescue_price_from_text(rescued_price)
            # write into extracted_items.csv: Number, Title, Price, Weight, Size, Page, Table Index, Raw Cell
            # Use empty weight/size/table index for rescued rows
            with open(EXTRACTED, 'a', newline='', encoding='utf-8') as outf:
                w = csv.writer(outf)
                norm_title = ' '.join(title.split()) if title else ''
                norm_raw = ' '.join((raw or '').split())
                w.writerow([number, norm_title, rp or rescued_price, '', '', page_num, '', norm_raw])
            rescue_results.append({**ex, 'RescuedPrice': rp or rescued_price})
        else:
            remaining.append({**ex, 'Reason': 'no_price_found'})

# write remaining extras
with open(OUT_EXTRA, 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(remaining[0].keys()) if remaining else ['Number','Title','Page','Table','Raw Cell','Reason'])
    w.writeheader()
    for r in remaining:
        w.writerow(r)

print('Rescued', len(rescue_results), 'rows; remaining', len(remaining))
if rescue_results:
    print('Sample rescued:')
    for r in rescue_results[:5]:
        print(r)
if remaining:
    print('Remaining (first 5):')
    for r in remaining[:5]:
        print(r)
