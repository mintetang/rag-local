from pathlib import Path

from app.config import settings
from app.ingestion.pdf_loader import load_pdf
from app.ingestion.chunker import create_chunks
from app.embeddings.ollama_embeddings import OllamaEmbeddings
from app.retrieval.vector_store import VectorStore


def ingest_pdf(pdf_path: str | Path) -> dict:
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")

    pages = load_pdf(pdf_path)

    chunks = create_chunks(
        pages,
        chunk_size=settings.chunk_size,
        overlap=settings.chunk_overlap
    )

    if not chunks:
        raise ValueError("No extractable text found in PDF.")

    embedder = OllamaEmbeddings()
    vector_store = VectorStore()

    # Embeddings are generated first; add_chunks replaces this source transactionally.
    embeddings = embedder.embed_texts(
        [chunk["text"] for chunk in chunks]
    )

    vector_store.add_chunks(chunks, embeddings)

    return {
        "status": "success",
        "source": pdf_path.name,
        "pages_extracted": len(pages),
        "chunks_created": len(chunks),
        "embedding_model": settings.embedding_model
    }
