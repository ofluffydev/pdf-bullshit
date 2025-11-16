import pdfplumber
import os

pdf_folder = "in"
pdf_files = [f for f in os.listdir(pdf_folder) if f.endswith(".pdf")]

for pdf_file in pdf_files:
    pdf_path = os.path.join(pdf_folder, pdf_file)
    with pdfplumber.open(pdf_path) as pdf:
        print(f"Analyzing: {pdf_file}")
        for i, page in enumerate(pdf.pages):
            print(f"Page {i+1} size: {page.width}x{page.height}")
            text = page.extract_text()
            print(f"Text sample:\n{text[:500] if text else 'No text found'}\n---")
            tables = page.extract_tables()
            if tables:
                print(f"Found {len(tables)} tables on page {i+1}")
                for t_idx, table in enumerate(tables):
                    print(f"Table {t_idx+1} sample: {table[:2]}")
            else:
                print("No tables found on this page.")
            print("====")
