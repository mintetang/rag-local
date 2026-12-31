"""Consistent read access to existing originals and indexed document chunks."""

from __future__ import annotations

from dataclasses import dataclass
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
from typing import Callable

import pymupdf
from psycopg import Connection, sql

from app.config import settings
from app.db import connect


EXTRACTION_VERSION = "rag-indexed-pages-v1"


class DocumentSnapshotError(ValueError):
    """Raised when indexed/source content is missing or internally inconsistent."""


@dataclass(frozen=True)
class IndexedChunk:
    chunk_id: str
    chunk_index: int
    text: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class IndexedPage:
    page_number: int
    text: str
    chunks: tuple[IndexedChunk, ...]


@dataclass(frozen=True)
class DocumentSnapshot:
    source: str
    source_sha256: str
    extraction_sha256: str
    extraction_version: str
    content_type: str
    is_paginated: bool
    total_physical_pages: int | None
    pages: tuple[IndexedPage, ...]
    total_indexed_characters: int
    limitation_reasons: tuple[str, ...] = ()

    @property
    def available_pages(self) -> tuple[int, ...]:
        if not self.is_paginated:
            return ()
        return tuple(page.page_number for page in self.pages)


def _qualified(schema: str, table: str) -> sql.Composed:
    return sql.SQL("{}.{}").format(sql.Identifier(schema), sql.Identifier(table))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise DocumentSnapshotError("Original text file encoding is unsupported.") from exc
    if not text.strip():
        raise DocumentSnapshotError("Original text file is empty.")
    return text


def _physical_page_count(data: bytes, file_type: str) -> int | None:
    try:
        with pymupdf.open(stream=data, filetype=file_type) as document:
            count = len(document)
        return count if count > 0 else None
    except Exception:
        return None


def _longest_overlap(left: str, right: str, maximum: int = 4096) -> int:
    upper = min(len(left), len(right), maximum)
    for size in range(upper, 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def _assemble_page(rows: list[tuple[str, int, str]]) -> tuple[str, tuple[IndexedChunk, ...]]:
    text = ""
    chunks: list[IndexedChunk] = []
    for chunk_id, chunk_index, chunk_text in rows:
        overlap = _longest_overlap(text, chunk_text) if text else 0
        start = len(text) - overlap
        if not text:
            text = chunk_text
            start = 0
        else:
            text += chunk_text[overlap:]
        chunks.append(
            IndexedChunk(
                chunk_id=str(chunk_id),
                chunk_index=chunk_index,
                text=chunk_text,
                start_offset=start,
                end_offset=start + len(chunk_text),
            )
        )
    return text, tuple(chunks)


def canonical_extraction_sha256(
    pages: tuple[IndexedPage, ...], version: str = EXTRACTION_VERSION
) -> str:
    """Hash all indexed page streams; names, category, time, and chunk IDs are excluded."""
    canonical = {
        "version": version,
        "pages": [
            {"page": page.page_number, "text": page.text}
            for page in sorted(pages, key=lambda item: item.page_number)
        ],
    }
    payload = json.dumps(
        canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return _sha256(payload)


class KnowledgeMapDocumentSource:
    """Read a repeatable document snapshot from the accepted RAG storage."""

    def __init__(
        self,
        *,
        schema: str | None = None,
        text_dir: str | Path | None = None,
        connection_factory: Callable[[], Connection] = connect,
    ):
        self.schema = schema or settings.pg_schema
        self.text_dir = Path(text_dir or settings.text_dir).resolve()
        self.connection_factory = connection_factory

    def load(self, source: str) -> DocumentSnapshot:
        with self.connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            return self.read(conn, source)

    @contextmanager
    def persistence_guard(self, source: str):
        """Prevent concurrent replacement of a filesystem Markdown original on Windows."""
        if Path(source).suffix.casefold() != ".md" or os.name != "nt":
            yield
            return
        path = (self.text_dir / source).resolve()
        if path.parent != self.text_dir or not path.is_file():
            raise DocumentSnapshotError("Markdown original is missing from configured text storage.")

        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        )
        create_file.restype = wintypes.HANDLE
        handle = create_file(
            str(path),
            0x80000000,  # GENERIC_READ
            0x00000001,  # FILE_SHARE_READ: deny write and delete/replace while held
            None,
            3,  # OPEN_EXISTING
            0x00000080,  # FILE_ATTRIBUTE_NORMAL
            None,
        )
        invalid_handle = ctypes.c_void_p(-1).value
        if handle == invalid_handle:
            raise DocumentSnapshotError("Could not lock Markdown original during profile persistence.")
        try:
            yield
        finally:
            kernel32.CloseHandle(handle)

    def read(
        self,
        conn: Connection,
        source: str,
        *,
        lock_for_persistence: bool = False,
    ) -> DocumentSnapshot:
        if not source or Path(source).name != source:
            raise DocumentSnapshotError("Document source must be an exact indexed filename.")

        doc_table = _qualified(self.schema, "documents")
        file_table = _qualified(self.schema, "document_files")
        chunk_table = _qualified(self.schema, "document_chunks")
        with conn.cursor() as cur:
            lock_sql = " FOR UPDATE" if lock_for_persistence else ""
            cur.execute(
                sql.SQL("SELECT source FROM {} WHERE source = %s" + lock_sql).format(doc_table),
                (source,),
            )
            if cur.fetchone() is None:
                raise DocumentSnapshotError("Document is not indexed.")

            if lock_for_persistence:
                cur.execute(
                    sql.SQL(
                        "SELECT file_id FROM {} WHERE document_source = %s "
                        "ORDER BY file_role FOR SHARE"
                    ).format(file_table),
                    (source,),
                )
                cur.fetchall()

            cur.execute(
                sql.SQL(
                    "SELECT file_role, file_data, sha256, file_extension "
                    "FROM {} WHERE document_source = %s"
                ).format(file_table),
                (source,),
            )
            file_rows = cur.fetchall()
            chunk_lock = " FOR SHARE" if lock_for_persistence else ""
            cur.execute(
                sql.SQL(
                    "SELECT chunk_id, page, chunk_index, content FROM {} "
                    "WHERE source = %s ORDER BY page, chunk_index" + chunk_lock
                ).format(chunk_table),
                (source,),
            )
            chunk_rows = cur.fetchall()

        if not chunk_rows:
            raise DocumentSnapshotError("Document has no indexed chunks.")

        suffix = Path(source).suffix.casefold()
        file_by_role = {row[0]: row for row in file_rows}
        limitations: list[str] = []
        source_text: str | None = None
        if suffix == ".md":
            path = (self.text_dir / source).resolve()
            if path.parent != self.text_dir or not path.is_file():
                raise DocumentSnapshotError("Markdown original is missing from configured text storage.")
            source_bytes = path.read_bytes()
            source_sha256 = _sha256(source_bytes)
            source_text = _decode_text(source_bytes)
            is_paginated = False
            content_type = "markdown"
            total_physical_pages = None
        else:
            original = file_by_role.get("original")
            if original is None:
                raise DocumentSnapshotError("PostgreSQL original file is missing.")
            source_bytes = bytes(original[1])
            stored_sha256 = str(original[2]).lower()
            calculated_sha256 = _sha256(source_bytes)
            if calculated_sha256 != stored_sha256:
                raise DocumentSnapshotError("Stored original-file SHA256 does not match its content.")
            source_sha256 = stored_sha256
            content_type = suffix.lstrip(".") or "unknown"
            is_paginated = suffix in {".pdf", ".docx"}
            if suffix == ".pdf":
                total_physical_pages = _physical_page_count(source_bytes, "pdf")
            elif suffix == ".docx":
                companion = file_by_role.get("view_pdf")
                total_physical_pages = (
                    _physical_page_count(bytes(companion[1]), "pdf")
                    if companion is not None else None
                )
                if total_physical_pages is None:
                    limitations.append("physical_page_count_unavailable")
            else:
                source_text = _decode_text(source_bytes)
                is_paginated = False
                total_physical_pages = None

        grouped: dict[int, list[tuple[str, int, str]]] = {}
        for chunk_id, page_number, chunk_index, content in chunk_rows:
            if page_number is None or chunk_index is None or not isinstance(content, str) or not content.strip():
                raise DocumentSnapshotError("Indexed chunks contain missing page, order, or text data.")
            page_number = int(page_number)
            chunk_index = int(chunk_index)
            if chunk_index < 1:
                raise DocumentSnapshotError("Indexed chunk ordering is invalid.")
            if is_paginated and page_number < 1:
                raise DocumentSnapshotError("Paginated document has a nonphysical page marker.")
            if not is_paginated and page_number != 0:
                raise DocumentSnapshotError("Non-paginated document has unexpected physical pages.")
            grouped.setdefault(page_number, []).append((str(chunk_id), chunk_index, content))

        pages_list: list[IndexedPage] = []
        for page_number in sorted(grouped):
            rows = sorted(grouped[page_number], key=lambda row: row[1])
            indices = [row[1] for row in rows]
            if indices != list(range(1, len(indices) + 1)):
                raise DocumentSnapshotError("Indexed chunk sequence is missing or duplicated.")
            page_text, chunks = _assemble_page(rows)
            if not page_text.strip():
                raise DocumentSnapshotError("Indexed page has no usable text.")
            pages_list.append(IndexedPage(page_number, page_text, chunks))

        pages = tuple(pages_list)
        if not pages:
            raise DocumentSnapshotError("Document has no usable indexed content.")
        if source_text is not None:
            if len(pages) != 1 or pages[0].text != source_text.strip():
                raise DocumentSnapshotError("Original text and indexed text are inconsistent.")
        if is_paginated and total_physical_pages is not None:
            if any(page.page_number > total_physical_pages for page in pages):
                raise DocumentSnapshotError("Indexed page number exceeds physical page count.")
        elif is_paginated:
            limitations.append("physical_page_count_unavailable")

        return DocumentSnapshot(
            source=source,
            source_sha256=source_sha256,
            extraction_sha256=canonical_extraction_sha256(
                pages, settings.knowledge_map_extraction_version
            ),
            extraction_version=settings.knowledge_map_extraction_version,
            content_type=content_type,
            is_paginated=is_paginated,
            total_physical_pages=total_physical_pages,
            pages=pages,
            total_indexed_characters=sum(len(page.text) for page in pages),
            limitation_reasons=tuple(dict.fromkeys(limitations)),
        )
