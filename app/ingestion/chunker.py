import hashlib

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    """Split text into overlapping chunks, preferring whitespace boundaries."""
    if not text or not text.strip():
        return []

    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    text = text.strip()
    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + chunk_size * 0.7:
                end = boundary

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(0, end - overlap)

        # Avoid starting the next chunk in the middle of a word.
        while start < len(text) and text[start].isspace():
            start += 1

    return chunks


def create_chunks(pages: list[dict], chunk_size: int = 1000, overlap: int = 200) -> list[dict]:
    """Create chunks with source, page, and unique chunk ID metadata."""
    result = []

    for page_data in pages:
        chunks = chunk_text(page_data["text"], chunk_size, overlap)

        for index, content in enumerate(chunks, start=1):
            raw_id = f'{page_data["source"]}|{page_data["page"]}|{index}'
            chunk_id = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:16]

            result.append({
                "chunk_id": chunk_id,
                "source": page_data["source"],
                "page": page_data["page"],
                "chunk_index": index,
                "text": content
            })

    return result
