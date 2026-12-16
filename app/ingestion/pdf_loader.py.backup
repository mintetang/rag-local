from pathlib import Path

import pymupdf


def load_pdf(pdf_path: str | Path, source_name: str | None = None) -> list[dict]:
    """Extract text page-by-page from a PDF.

    source_name allows an internally converted DOCX PDF to retain the original
    DOCX filename in RAG metadata and citations. Existing PDF callers are
    unchanged because the default remains the PDF filename.
    """
    pdf_path = Path(pdf_path)
    source = source_name or pdf_path.name
    pages = []

    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()
            if text:
                pages.append({
                    "source": source,
                    "page": page_number,
                    "text": text,
                })

    return pages
