from pathlib import Path
import os
import shutil
import subprocess
import tempfile

from app.config import settings
from app.ingestion.pdf_loader import load_pdf
from app.ingestion.chunker import create_chunks
from app.embeddings.ollama_embeddings import OllamaEmbeddings
from app.retrieval.vector_store import VectorStore


def _index_pages(pages: list[dict], source: str) -> dict:
    """Chunk, embed and index page-based content for one original source."""
    chunks = create_chunks(
        pages,
        chunk_size=settings.chunk_size,
        overlap=settings.chunk_overlap,
    )

    if not chunks:
        raise ValueError(f"No extractable text found in {source}.")

    embedder = OllamaEmbeddings()
    vector_store = VectorStore()
    embeddings = embedder.embed_texts([chunk["text"] for chunk in chunks])
    vector_store.add_chunks(chunks, embeddings)

    return {
        "status": "success",
        "source": source,
        "pages_extracted": len(pages),
        "chunks_created": len(chunks),
        "embedding_model": settings.embedding_model,
    }


def ingest_pdf_bytes(file_data: bytes, source_name: str) -> dict:
    """Index a PDF supplied as bytes, using only a temporary processing file."""
    if not isinstance(file_data, bytes) or not file_data:
        raise ValueError("PDF document is empty.")
    if Path(source_name).name != source_name or Path(source_name).suffix.lower() != ".pdf":
        raise ValueError("A valid PDF filename is required.")
    if not file_data.startswith(b"%PDF-"):
        raise ValueError("The supplied content does not appear to be a valid PDF.")

    with tempfile.TemporaryDirectory(prefix="rag_pdf_") as work_dir:
        temp_pdf = Path(work_dir) / source_name
        temp_pdf.write_bytes(file_data)
        pages = load_pdf(temp_pdf)
    return _index_pages(pages, source_name)


def _decode_text_bytes(file_data: bytes) -> str:
    if not file_data:
        raise ValueError("Uploaded text document is empty.")
    try:
        text = file_data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = file_data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise ValueError("Text file must use UTF-8 or UTF-16 encoding.") from exc
    if not text.strip():
        raise ValueError("No extractable text found in the uploaded document.")
    return text


def ingest_text_bytes(file_data: bytes, source_name: str) -> dict:
    """Index TXT/Markdown bytes directly, without creating a permanent file."""
    suffix = Path(source_name).suffix.lower()
    if Path(source_name).name != source_name or suffix not in {".txt", ".md"}:
        raise ValueError("A valid TXT or Markdown filename is required.")
    text = _decode_text_bytes(file_data)
    pages = [{"source": source_name, "page": 0, "text": text}]
    result = _index_pages(pages, source_name)
    result["pages_extracted"] = None
    result["content_type"] = "markdown" if suffix == ".md" else "text"
    return result


def ingest_docx_bytes(file_data: bytes, source_name: str) -> tuple[dict, bytes]:
    """Convert and index DOCX bytes in temporary storage; return companion PDF bytes.

    The returned PDF is intended to be stored in PostgreSQL as file_role='view_pdf'.
    No persistent DOCX or .page_views file is created by this function.
    """
    if not isinstance(file_data, bytes) or not file_data:
        raise ValueError("DOCX document is empty.")
    if Path(source_name).name != source_name or Path(source_name).suffix.lower() != ".docx":
        raise ValueError("A valid DOCX filename is required.")

    with tempfile.TemporaryDirectory(prefix="rag_docx_") as work_dir:
        work_path = Path(work_dir)
        temp_docx = work_path / source_name
        temp_docx.write_bytes(file_data)
        converted_pdf = _convert_docx_to_pdf(temp_docx, work_path)
        if not converted_pdf.is_file() or converted_pdf.stat().st_size == 0:
            raise RuntimeError("DOCX page-view conversion produced an empty PDF.")
        companion_data = converted_pdf.read_bytes()
        pages = load_pdf(converted_pdf, source_name=source_name)

    result = _index_pages(pages, source_name)
    result["conversion"] = "LibreOffice DOCX-to-PDF (temporary page-view companion)"
    result["page_view_pdf"] = f"{source_name}.pdf"
    return result, companion_data


def ingest_pdf(pdf_path: str | Path) -> dict:
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")

    pages = load_pdf(pdf_path)
    return _index_pages(pages, pdf_path.name)


def _find_libreoffice() -> str:
    """Find LibreOffice without requiring it to be added to Windows PATH."""
    configured = settings.libreoffice_path
    candidates = [configured] if configured else []
    candidates.extend([
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ])

    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))

    raise FileNotFoundError(
        "LibreOffice was not found. Install LibreOffice, add soffice.exe to PATH, "
        "or set LIBREOFFICE_PATH in the project's .env file."
    )


def _convert_docx_to_pdf(docx_path: Path, output_dir: Path) -> Path:
    """Convert one DOCX to PDF using an isolated LibreOffice user profile."""
    executable = _find_libreoffice()
    output_dir.mkdir(parents=True, exist_ok=True)

    profile_dir = output_dir / "lo_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)

    command = [
        executable,
        f"-env:UserInstallation={profile_dir.as_uri()}",
        "--headless",
        "--convert-to",
        "pdf:writer_pdf_Export",
        "--outdir",
        str(output_dir),
        str(docx_path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=int(settings.docx_conversion_timeout_seconds),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(
            f"LibreOffice conversion exceeded {settings.docx_conversion_timeout_seconds} seconds."
        ) from exc

    converted_pdf = output_dir / f"{docx_path.stem}.pdf"
    if result.returncode != 0 or not converted_pdf.is_file():
        details = (result.stderr or result.stdout or "No diagnostic output.").strip()
        raise RuntimeError(f"DOCX-to-PDF conversion failed: {details}")

    return converted_pdf


def docx_page_view_path(docx_path: str | Path) -> Path:
    """Return the retained companion PDF path for a DOCX source."""
    docx_path = Path(docx_path).resolve()
    docx_dir = Path(settings.docx_dir).resolve()
    if docx_path.parent != docx_dir or docx_path.suffix.lower() != ".docx":
        raise ValueError("DOCX path must be an original document inside the configured DOCX directory.")
    companion_dir = (docx_dir / ".page_views").resolve()
    companion_dir.mkdir(parents=True, exist_ok=True)
    return (companion_dir / f"{docx_path.name}.pdf").resolve()


def create_docx_page_view(docx_path: str | Path) -> Path:
    """Create or refresh the retained PDF companion used for DOCX page navigation."""
    docx_path = Path(docx_path).resolve()
    if not docx_path.is_file() or docx_path.suffix.lower() != ".docx":
        raise FileNotFoundError(f"DOCX not found: {docx_path}")

    target_path = docx_page_view_path(docx_path)
    temp_root = Path(settings.docx_temp_dir)
    temp_root.mkdir(parents=True, exist_ok=True)

    # Convert in an isolated temporary directory, then atomically publish the
    # companion PDF only after LibreOffice has produced a valid file.
    with tempfile.TemporaryDirectory(prefix="docx_view_", dir=temp_root) as work_dir:
        converted_pdf = _convert_docx_to_pdf(docx_path, Path(work_dir))
        if not converted_pdf.is_file() or converted_pdf.stat().st_size == 0:
            raise RuntimeError("DOCX page-view conversion produced an empty PDF.")
        staging_path = target_path.with_name(target_path.name + ".tmp")
        shutil.copy2(converted_pdf, staging_path)
        staging_path.replace(target_path)

    return target_path


def ingest_docx(docx_path: str | Path) -> dict:
    """Convert DOCX to a retained companion PDF and index its page-based text.

    The original DOCX remains the indexed source name and downloadable file.
    The companion PDF is retained under DOCX_DIR/.page_views for page navigation.
    """
    docx_path = Path(docx_path).resolve()

    if not docx_path.is_file():
        raise FileNotFoundError(f"DOCX not found: {docx_path}")
    if docx_path.suffix.lower() != ".docx":
        raise ValueError("Only DOCX files are supported by this ingestion function.")

    temp_root = Path(settings.docx_temp_dir)
    temp_root.mkdir(parents=True, exist_ok=True)

    # Use one conversion for both extraction and the retained page-view PDF.
    with tempfile.TemporaryDirectory(prefix="docx_", dir=temp_root) as work_dir:
        converted_pdf = _convert_docx_to_pdf(docx_path, Path(work_dir))
        pages = load_pdf(converted_pdf, source_name=docx_path.name)

        companion_path = docx_page_view_path(docx_path)
        staging_path = companion_path.with_name(companion_path.name + ".tmp")
        shutil.copy2(converted_pdf, staging_path)
        staging_path.replace(companion_path)

    result = _index_pages(pages, docx_path.name)
    result["conversion"] = "LibreOffice DOCX-to-PDF (retained page-view companion)"
    result["page_view_pdf"] = companion_path.name
    return result


def ingest_text_file(text_path: str | Path) -> dict:
    """Index a UTF text file (TXT or Markdown) as text-based evidence."""
    text_path = Path(text_path)
    if not text_path.is_file():
        raise FileNotFoundError(f"Text document not found: {text_path}")
    if text_path.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("Only TXT and Markdown files are supported by this ingestion function.")

    raw = text_path.read_bytes()
    text = _decode_text_bytes(raw)

    # The database page column is NOT NULL; use 0 as the non-paginated sentinel.
    # The QA layer treats page=0 as a text-file chunk, not a PDF page.
    pages = [{"source": text_path.name, "page": 0, "text": text}]
    result = _index_pages(pages, text_path.name)
    result["pages_extracted"] = None
    result["chunks_created"] = result.pop("chunks_created")
    result["content_type"] = "markdown" if text_path.suffix.lower() == ".md" else "text"
    return result
