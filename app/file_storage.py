"""PostgreSQL BYTEA storage helpers for original documents and companion PDFs."""

import hashlib
from typing import Any

from app.config import settings
from app.db import connect


_ALLOWED_FILE_ROLES = {"original", "view_pdf"}


def _qualified_table_name() -> str:
    """Return the configured document_files table name, safely quoted."""
    schema = settings.pg_schema
    if not isinstance(schema, str) or not schema:
        raise ValueError("The PostgreSQL schema name is not configured.")

    quoted_schema = '"' + schema.replace('"', '""') + '"'
    return f"{quoted_schema}.document_files"


def store_document_file(
    *,
    document_source: str,
    file_role: str,
    filename: str,
    file_extension: str,
    mime_type: str,
    file_data: bytes,
) -> dict[str, Any]:
    """Insert or replace one stored file for a document.

    Each document can have one original and, when applicable, one companion
    view PDF. On replacement, the existing file_id and created_at are retained.
    """
    if not document_source or not document_source.strip():
        raise ValueError("document_source must not be empty.")
    if file_role not in _ALLOWED_FILE_ROLES:
        raise ValueError(
            f"Unsupported file_role {file_role!r}; "
            f"expected one of {sorted(_ALLOWED_FILE_ROLES)}."
        )
    if not filename or not filename.strip():
        raise ValueError("filename must not be empty.")
    if not mime_type or not mime_type.strip():
        raise ValueError("mime_type must not be empty.")
    if not isinstance(file_data, (bytes, bytearray, memoryview)):
        raise TypeError("file_data must be bytes-like.")

    data = bytes(file_data)
    extension = file_extension.strip().lower().lstrip(".")
    if not extension:
        raise ValueError("file_extension must not be empty.")

    sha256 = hashlib.sha256(data).hexdigest()
    file_size = len(data)
    table = _qualified_table_name()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO {table} (
                    document_source, file_role, filename, file_extension,
                    mime_type, file_data, file_size, sha256
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (document_source, file_role)
                DO UPDATE SET
                    filename = EXCLUDED.filename,
                    file_extension = EXCLUDED.file_extension,
                    mime_type = EXCLUDED.mime_type,
                    file_data = EXCLUDED.file_data,
                    file_size = EXCLUDED.file_size,
                    sha256 = EXCLUDED.sha256,
                    updated_at = NOW()
                RETURNING
                    file_id, document_source, file_role, filename,
                    file_extension, mime_type, file_size, sha256,
                    created_at, updated_at
                """,
                (
                    document_source, file_role, filename, extension,
                    mime_type, data, file_size, sha256,
                ),
            )
            row = cur.fetchone()

    return {
        "file_id": row[0],
        "document_source": row[1],
        "file_role": row[2],
        "filename": row[3],
        "file_extension": row[4],
        "mime_type": row[5],
        "file_size": row[6],
        "sha256": row[7],
        "created_at": row[8],
        "updated_at": row[9],
    }


def get_document_file(
    *,
    document_source: str,
    file_role: str,
) -> dict[str, Any] | None:
    """Retrieve a stored file, including its BYTEA content."""
    if file_role not in _ALLOWED_FILE_ROLES:
        raise ValueError(
            f"Unsupported file_role {file_role!r}; "
            f"expected one of {sorted(_ALLOWED_FILE_ROLES)}."
        )

    table = _qualified_table_name()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    file_id, document_source, file_role, filename,
                    file_extension, mime_type, file_data, file_size,
                    sha256, created_at, updated_at
                FROM {table}
                WHERE document_source = %s AND file_role = %s
                """,
                (document_source, file_role),
            )
            row = cur.fetchone()

    if row is None:
        return None

    return {
        "file_id": row[0],
        "document_source": row[1],
        "file_role": row[2],
        "filename": row[3],
        "file_extension": row[4],
        "mime_type": row[5],
        "file_data": bytes(row[6]),
        "file_size": row[7],
        "sha256": row[8],
        "created_at": row[9],
        "updated_at": row[10],
    }


def delete_document_file(
    *,
    document_source: str,
    file_role: str,
) -> bool:
    """Delete one stored file. Return True if a row was deleted."""
    if file_role not in _ALLOWED_FILE_ROLES:
        raise ValueError(
            f"Unsupported file_role {file_role!r}; "
            f"expected one of {sorted(_ALLOWED_FILE_ROLES)}."
        )

    table = _qualified_table_name()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                DELETE FROM {table}
                WHERE document_source = %s AND file_role = %s
                """,
                (document_source, file_role),
            )
            deleted = cur.rowcount

    return deleted > 0
