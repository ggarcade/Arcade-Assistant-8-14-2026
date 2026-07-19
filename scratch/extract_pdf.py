import PyPDF2
import os

pdf_path = os.path.join(os.path.expanduser("~"), "Downloads", "uspto_2025-06-09_21-07-27.pdf")
with open(pdf_path, 'rb') as f:
    reader = PyPDF2.PdfReader(f)
    print(f'Total pages: {len(reader.pages)}')
    print('='*80)
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        print(f'--- PAGE {i+1} ---')
        print(text)
        print()
