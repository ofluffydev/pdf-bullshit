import os
import csv
import pdfplumber
import re

PDF = 'in/cr tools and spare parts 2025.7 (5)-2.pdf'
OUT_DIR = 'images'
os.makedirs(OUT_DIR, exist_ok=True)

images_index = []

with pdfplumber.open(PDF) as pdf:
    for p_idx, page in enumerate(pdf.pages, start=1):
        for img in page.images:
            # bbox in pdfplumber image dict: x0, top, x1, bottom
            bbox = (img.get('x0'), img.get('top'), img.get('x1'), img.get('bottom'))
            # crop and save image
            try:
                cropped = page.crop(bbox)
                img_obj = cropped.to_image(resolution=150)
                fname = f"p{p_idx}_{img.get('name')}.png"
                outpath = os.path.join(OUT_DIR, fname)
                # save PIL image
                img_obj.original.save(outpath)
                images_index.append({
                    'page': p_idx,
                    'name': img.get('name'),
                    'file': outpath,
                    'x0': img.get('x0'),
                    'x1': img.get('x1'),
                    'y0': img.get('y0'),
                    'y1': img.get('y1'),
                    'doctop': img.get('doctop')
                })
            except Exception as e:
                print('error saving image on page', p_idx, img.get('name'), e)

# write images index
with open('images_index.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['page','name','file','x0','x1','y0','y1','doctop'])
    w.writeheader()
    for r in images_index:
        w.writerow(r)

# Map items by locating word positions for each Number
items = []
with open('extracted_items.csv', newline='', encoding='utf-8') as f:
    r = csv.DictReader(f)
    for row in r:
        items.append(row)

# helper normalize
def norm_token(s):
    return re.sub(r'[^0-9A-Za-z\.\-()]', '', s or '').upper()

mappings = []
with pdfplumber.open(PDF) as pdf:
    # group images per page
    imgs_by_page = {}
    for im in images_index:
        imgs_by_page.setdefault(im['page'], []).append(im)

    for page_num in range(1, len(pdf.pages)+1):
        page = pdf.pages[page_num-1]
        words = page.extract_words()
        # build quick index mapping normalized word->doctop for words that look like 'NO.' tokens
        word_map = []
        for w in words:
            word_map.append({'text': w.get('text'), 'doctop': w.get('doctop')})

        # items on this page
        page_items = [it for it in items if it['Page'] and int(it['Page'])==page_num]
        # find doctop for each item
        item_positions = []
        for it in page_items:
            num = it['Number']
            nnum = norm_token(num)
            found = None
            for wm in word_map:
                if nnum and norm_token(wm['text']).startswith(nnum):
                    found = wm['doctop']
                    break
            item_positions.append((it['Number'], found))

        # for each image, map to nearest item by doctop
        for im in imgs_by_page.get(page_num, []):
            img_doctop = im.get('doctop')
            best = None
            best_dist = None
            for num, pos in item_positions:
                if pos is None or img_doctop is None:
                    continue
                dist = abs(img_doctop - pos)
                if best is None or dist < best_dist:
                    best = num
                    best_dist = dist
            if best:
                mappings.append({'Number': best, 'image': im['file'], 'page': page_num, 'img_doctop': img_doctop, 'item_doctop': pos, 'distance': best_dist})

# write mappings
with open('item_images.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['Number','image','page','img_doctop','item_doctop','distance'])
    w.writeheader()
    for m in mappings:
        w.writerow(m)

print('Extracted', len(images_index), 'images; created', len(mappings), 'mappings')
