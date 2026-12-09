from app.config import settings
from app.db import connect, ensure_schema


def _vector_literal(values: list[float]) -> str:
    if len(values) != 768:
        raise ValueError(f"Expected 768-dimensional embedding, received {len(values)}")
    return "[" + ",".join(str(float(v)) for v in values) + "]"



class VectorStore:
    def __init__(self):
        ensure_schema()
        self.schema = settings.pg_schema

    def add_chunks(self, chunks: list[dict], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings count must match.")
        source = chunks[0]["source"]
        if any(c["source"] != source for c in chunks):
            raise ValueError("Batch ingestion must contain chunks from one source.")
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'INSERT INTO "{self.schema}".documents(source) VALUES (%s) '
                    'ON CONFLICT(source) DO UPDATE SET updated_at=NOW()', (source,)
                )
                cur.execute(f'DELETE FROM "{self.schema}".document_chunks WHERE source=%s', (source,))
                cur.executemany(
                    f'''INSERT INTO "{self.schema}".document_chunks
                    (chunk_id, source, page, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s::vector)''',
                    [(c["chunk_id"], c["source"], c["page"], c["chunk_index"], c["text"], _vector_literal(e))
                     for c, e in zip(chunks, embeddings)]
                )
            conn.commit()

    def search(self, query_embedding: list[float], top_k: int | None = None,
               source: str | None = None, min_similarity: float = 0.0) -> list[dict]:
        top_k = top_k or settings.top_k
        vec = _vector_literal(query_embedding)
        source_clause = "AND source = %s" if source else ""
        sql = f'''SELECT chunk_id, content, source, page, chunk_index,
                    embedding <=> %s::vector AS distance,
                    1 - (embedding <=> %s::vector) AS similarity
                   FROM "{self.schema}".document_chunks
                   WHERE 1 - (embedding <=> %s::vector) >= %s {source_clause}
                   ORDER BY embedding <=> %s::vector LIMIT %s'''
        params = [vec, vec, vec, float(min_similarity)]
        if source:
            params.append(source)
        params.extend([vec, int(top_k)])
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        return [
            {"chunk_id": r[0], "text": r[1], "source": r[2], "page": r[3],
             "chunk_index": r[4], "distance": float(r[5]), "similarity": float(r[6] )}
            for r in rows
        ]

    def delete_document(self, source: str):
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'DELETE FROM "{self.schema}".documents WHERE source=%s', (source,))
                deleted = cur.rowcount
            conn.commit()
        return "deleted" if deleted else "not_found"



    def list_documents(self) -> list[dict]:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'''SELECT d.source, COUNT(c.chunk_id) FROM "{self.schema}".documents d
                    LEFT JOIN "{self.schema}".document_chunks c ON c.source=d.source
                    GROUP BY d.source ORDER BY d.source''')
                return [{"source": r[0], "chunks": int(r[1])} for r in cur.fetchall()]


    def count_chunks(self) -> int:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.schema}".document_chunks')
                return int(cur.fetchone()[0])
