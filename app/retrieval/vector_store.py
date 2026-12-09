import re
from app.config import settings
from app.db import connect, ensure_schema
from app.profiling import profile_stage, set_profile_value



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
        with profile_stage("postgres.vector_search"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    rows = cur.fetchall()
        set_profile_value("last_vector_search_rows", len(rows))
        return [
            {"chunk_id": r[0], "text": r[1], "source": r[2], "page": r[3],
             "chunk_index": r[4], "distance": float(r[5]), "similarity": float(r[6])}
            for r in rows
        ]

    def search_lexical(self, query: str, query_embedding: list[float],
                       top_k: int | None = None, source: str | None = None,
                       min_similarity: float = 0.0) -> list[dict]:
        # Keyword overlap fallback, with cosine similarity retained as a quality gate.
        top_k = top_k or settings.top_k
        tokens = list(dict.fromkeys(
            t for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}", query)
            if t.casefold() not in {"what", "which", "that", "with", "from", "were", "have", "about"}
        ))
        if not tokens:
            return []
        vec = _vector_literal(query_embedding)
        source_clause = "AND source = %s" if source else ""
        score = " + ".join(["CASE WHEN content ILIKE %s THEN 1 ELSE 0 END"] * len(tokens))
        where = " OR ".join(["content ILIKE %s"] * len(tokens))
        sql = (
            f'SELECT chunk_id, content, source, page, chunk_index, '
            f'embedding <=> %s::vector AS distance, '
            f'1 - (embedding <=> %s::vector) AS similarity, ({score}) AS lexical_score '
            f'FROM "{self.schema}".document_chunks WHERE ({where}) '
            f'AND 1 - (embedding <=> %s::vector) >= %s {source_clause} '
            f'ORDER BY lexical_score DESC, embedding <=> %s::vector LIMIT %s'
        )
        likes = [f"%{t}%" for t in tokens]
        params = [vec, vec] + likes + likes + [vec, float(min_similarity)]
        if source:
            params.append(source)
        params.extend([vec, int(top_k)])
        with profile_stage("postgres.lexical_search"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    rows = cur.fetchall()
        set_profile_value("last_lexical_search_rows", len(rows))
        return [{"chunk_id": r[0], "text": r[1], "source": r[2], "page": r[3],
                 "chunk_index": r[4], "distance": float(r[5]), "similarity": float(r[6]),
                 "lexical_score": int(r[7])} for r in rows]



    def search_exact(self, term: str, source: str | None = None) -> dict:
        """Search every indexed chunk for a case-insensitive exact word or phrase.

        Single tokens use PostgreSQL word boundaries; multi-word terms use
        literal case-insensitive phrase matching. No vector threshold or top-K
        limit is applied.
        """
        term = (term or "").strip()
        if not term:
            raise ValueError("Exact-search term cannot be empty.")

        is_phrase = bool(re.search(r"\s", term))
        source_clause = "AND source = %s" if source else ""
        if is_phrase:
            predicate = "strpos(lower(content), lower(%s)) > 0"
            match_params = [term]
            match_type = "phrase"
        else:
            predicate = "content ~* %s"
            match_params = [r"\m" + re.escape(term) + r"\M"]
            match_type = "word"

        sql = f'''SELECT chunk_id, content, source, page, chunk_index
                  FROM "{self.schema}".document_chunks
                  WHERE {predicate} {source_clause}
                  ORDER BY source, page, chunk_index'''
        params = list(match_params)
        if source:
            params.append(source)

        with profile_stage("postgres.exact_search"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    rows = cur.fetchall()

        # Count occurrences within each returned chunk. Because ingestion uses
        # overlapping chunks, an occurrence near a chunk boundary may be counted
        # in more than one chunk. This is intentional: counts are referencable
        # chunk-based matches, not deduplicated document-level occurrences.
        if match_type == "phrase":
            occurrence_pattern = re.compile(
                r"(?=(" + re.escape(term) + r"))",
                flags=re.IGNORECASE,
            )
        else:
            occurrence_pattern = re.compile(
                r"(?<!\w)(" + re.escape(term) + r")(?!\w)",
                flags=re.IGNORECASE,
            )

        matches = []
        by_source: dict[str, int] = {}
        total_matches = 0

        for row in rows:
            occurrence_count = sum(
                1 for _ in occurrence_pattern.finditer(row[1])
            )
            # The SQL predicate guarantees at least one match, but retain this
            # guard so Python/SQL boundary differences cannot create empty hits.
            if occurrence_count == 0:
                continue

            item = {
                "chunk_id": row[0],
                "text": row[1],
                "source": row[2],
                "page": row[3],
                "chunk_index": row[4],
                "match_type": match_type,
                "match_count": occurrence_count,
            }
            matches.append(item)
            total_matches += occurrence_count
            by_source[item["source"]] = (
                by_source.get(item["source"], 0) + occurrence_count
            )

        set_profile_value("last_exact_search_rows", len(matches))
        return {
            "term": term,
            "match_type": match_type,
            "source_filter": source,
            "total_matches": total_matches,
            "total_documents": len(by_source),
            "matches_by_source": [
                {"source": name, "matches": count}
                for name, count in sorted(by_source.items())
            ],
            "matches": matches,
        }

    def chunks_for_source_content(self, source: str) -> list[dict]:
        """Return every stored chunk for one exact source, in document order."""
        with profile_stage("postgres.full_source_chunk_fetch"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f'''SELECT chunk_id, content, source, page, chunk_index
                            FROM "{self.schema}".document_chunks
                            WHERE source = %s
                            ORDER BY page, chunk_index''',
                        (source,),
                    )
                    rows = cur.fetchall()
        set_profile_value("last_full_source_chunk_count", len(rows))
        return [
            {
                "chunk_id": r[0], "text": r[1], "source": r[2],
                "page": r[3], "chunk_index": r[4],
                "distance": 0.0, "similarity": 1.0, "lexical_score": 0,
            }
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
        with profile_stage("postgres.document_listing"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f'SELECT d.source, COUNT(ch.chunk_id) AS chunk_count, '
                        f'd.category_id, dc.name AS category_name, d.created_at, d.updated_at '
                        f'FROM "{self.schema}".documents d '
                        f'LEFT JOIN "{self.schema}".document_chunks ch ON ch.source=d.source '
                        f'LEFT JOIN "{self.schema}".document_categories dc ON dc.id=d.category_id '
                        f'GROUP BY d.source, d.category_id, dc.name, d.created_at, d.updated_at ORDER BY d.source'
                    )
                    rows = cur.fetchall()
        set_profile_value("document_count", len(rows))
        return [
            {
                "source": r[0],
                "chunks": int(r[1]),
                "category_id": r[2],
                "category_name": r[3],
                "created_at": r[4].isoformat() if r[4] else None,
                "updated_at": r[5].isoformat() if r[5] else None,
            }
            for r in rows
        ]



    def search_document_content(self, keyword: str, limit: int = 500) -> list[dict]:
        """Search indexed chunk text for a literal, case-insensitive keyword or phrase."""
        term = (keyword or "").strip()
        if not term:
            return []
        if len(term) > 200:
            raise ValueError("Search keyword must be 200 characters or fewer.")
        with profile_stage("postgres.document_keyword_search"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""SELECT source, page, chunk_index, content,
                                   GREATEST(
                                     0,
                                     (length(lower(content)) -
                                      length(replace(lower(content), lower(%s), ''))) /
                                     length(%s)
                                   ) AS occurrences
                            FROM "{self.schema}".document_chunks
                            WHERE content ILIKE %s
                            ORDER BY source, page NULLS LAST, chunk_index
                            LIMIT %s""",
                        (term, term, f"%{term}%", int(limit)),
                    )
                    rows = cur.fetchall()

        grouped: dict[str, dict] = {}
        for source, page, chunk_index, content, occurrences in rows:
            item = grouped.setdefault(source, {
                "source": source,
                "occurrence_count": 0,
                "matching_chunks": 0,
                "pages": [],
                "snippets": [],
            })
            item["occurrence_count"] += int(occurrences or 0)
            item["matching_chunks"] += 1
            if page is not None and page not in item["pages"]:
                item["pages"].append(page)
            text = str(content or "")
            pos = text.lower().find(term.lower())
            start = max(0, pos - 110)
            end = min(len(text), pos + len(term) + 170)
            snippet = text[start:end].strip()
            if start:
                snippet = "…" + snippet
            if end < len(text):
                snippet += "…"
            if len(item["snippets"]) < 3:
                item["snippets"].append({
                    "page": page,
                    "chunk_index": chunk_index,
                    "text": snippet,
                })
        return sorted(grouped.values(), key=lambda x: x["source"].casefold())

    def count_chunks(self) -> int:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.schema}".document_chunks')
                return int(cur.fetchone()[0])



    def document_exists(self, source: str) -> bool:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT EXISTS(SELECT 1 FROM "{self.schema}".documents WHERE source=%s)', (source,))
                return bool(cur.fetchone()[0])

    def count_documents(self) -> int:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.schema}".documents')
                return int(cur.fetchone()[0])

    def chunks_for_source(self, source: str) -> int:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.schema}".document_chunks WHERE source=%s', (source,))
                return int(cur.fetchone()[0])
