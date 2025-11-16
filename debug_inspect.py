import pdfplumber
pdf='in/cr tools and spare parts 2025.7 (5)-2.pdf'
with pdfplumber.open(pdf) as p:
    print('pages', len(p.pages))
    for i,pg in enumerate(p.pages[:3], start=1):
        t = pg.extract_tables()
        print('page', i, 'tables', len(t))
        if t:
            print('first table sample rows:', len(t[0]))
            for r in t[0][:3]:
                print(r)
