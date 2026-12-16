from pathlib import Path

import pymupdf
import pypdfium2 as pdfium


def _has_suspect_chinese_font(page, document) -> bool:
    """Detect the specific Chinese font mapping associated with bad extraction.

    The current trigger is a Type0 font using UniGB-UCS2-H without
    a ToUnicode mapping.
    """
    try:
        fonts = page.get_fonts(full=True)

        for font in fonts:
            # PyMuPDF font tuple:
            # xref, ext, type, basefont, name, encoding, referencer
            xref = font[0]
            font_type = font[2]
            encoding = font[5]

            if (
                font_type == "Type0"
                and encoding == "UniGB-UCS2-H"
                and xref > 0
            ):
                mapping_type, _ = document.xref_get_key(
                    xref, "ToUnicode"
                )

                if mapping_type in {"null", "none"}:
                    return True

    except Exception:
        # If font inspection fails, retain the primary extraction path.
        return False

    return False


def _extract_pdfium_page(pdf_document, page_index: int) -> str:
    """Extract text from one page using PDFium."""
    page = pdf_document[page_index]

    try:
        text_page = page.get_textpage()
        try:
            return text_page.get_text_range().strip()
        finally:
            text_page.close()
    finally:
        page.close()


def load_pdf(
    pdf_path: str | Path,
    source_name: str | None = None,
) -> list[dict]:
    """Extract PDF text page-by-page.

    PyMuPDF remains the primary extractor. PDFium is used for pages
    containing the identified problematic Chinese font mapping.

    source_name preserves the original DOCX filename when this loader
    is used on an internally converted DOCX PDF.
    """
    pdf_path = Path(pdf_path)
    source = source_name or pdf_path.name
    pages = []

    with pymupdf.open(pdf_path) as document:
        pdfium_document = None

        try:
            for page_number, page in enumerate(document, start=1):
                primary_text = page.get_text("text").strip()
                final_text = primary_text

                if _has_suspect_chinese_font(page, document):
                    try:
                        if pdfium_document is None:
                            pdfium_document = pdfium.PdfDocument(
                                str(pdf_path)
                            )

                        alternative_text = _extract_pdfium_page(
                            pdfium_document,
                            page_number - 1,
                        )

                        if alternative_text:
                            final_text = alternative_text

                    except Exception:
                        # Preserve PyMuPDF output if PDFium fails.
                        final_text = primary_text

                if final_text:
                    pages.append({
                        "source": source,
                        "page": page_number,
                        "text": final_text,
                    })

        finally:
            if pdfium_document is not None:
                pdfium_document.close()

    return pages
