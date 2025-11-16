import pdfplumber
p='in/cr tools and spare parts 2025.7 (5)-2.pdf'
with pdfplumber.open(p) as pdf:
    for i in range(1,4):
        page = pdf.pages[i-1]
        print('page', i, 'images count', len(page.images))
        for img in page.images[:5]:
            print(img)
        print('---')
