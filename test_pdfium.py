from pathlib import Path
import sys
import time

import pymupdf
import pypdfium2 as pdfium


if len(sys.argv) < 2:
    print("Usage: python test_pdfium.py <pdf_path>")
    sys.exit(1)

pdf_path = Path(sys.argv[1])

if not pdf_path.exists():
    print(f"PDF not found: {pdf_path}")
    sys.exit(1)


def test_pymupdf():
    start = time.perf_counter()
    pages = []

    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            pages.append(page.get_text("text"))

    return pages, time.perf_counter() - start


def test_pdfium():
    start = time.perf_counter()
    pages = []

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        for page in doc:
            textpage = page.get_textpage()
            try:
                pages.append(textpage.get_text_range())
            finally:
                textpage.close()
            page.close()
    finally:
        doc.close()

    return pages, time.perf_counter() - start


results = {}

for name, extractor in [
    ("PyMuPDF", test_pymupdf),
    ("PDFium", test_pdfium),
]:
    try:
        pages, elapsed = extractor()
        results[name] = pages

        output = Path(f"{name.lower()}_output.txt")
        output.write_text(
            "\n\n".join(
                f"===== PAGE {i + 1} =====\n{text}"
                for i, text in enumerate(pages)
            ),
            encoding="utf-8"
        )

        total_chars = sum(len(p) for p in pages)

        print(f"\n{name}")
        print(f"Pages extracted: {len(pages)}")
        print(f"Characters: {total_chars}")
        print(f"Time: {elapsed:.3f} seconds")
        print("Page 1 preview:")
        print(pages[0][:500] if pages else "(No text)")

    except Exception as exc:
        print(f"\n{name} ERROR: {exc}")

print("\nComparison complete.")
print("Check pymupdf_output.txt and pdfium_output.txt.")