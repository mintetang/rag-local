"""Transaction-aware PostgreSQL repository primitives for Knowledge Map.

Every operation receives the caller's psycopg connection. This module never
opens a connection, commits, or rolls back; the caller owns transaction scope.
"""

from __future__ import annotations

from typing import Any, Iterable
from uuid import UUID

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import settings


class KnowledgeMapRepository:
    """Persistence primitives scoped to one caller-managed transaction."""

    def __init__(self, conn: Connection, schema: str | None = None):
        self.conn = conn
        self.schema = schema or settings.pg_schema

    def _table(self, table: str) -> sql.Composed:
        return sql.SQL("{}.{}").format(sql.Identifier(self.schema), sql.Identifier(table))

    def _one(self, query: sql.Composed, params: tuple[Any, ...]) -> dict[str, Any] | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, params)
            row = cur.fetchone()
        return dict(row) if row is not None else None

    def _all(self, query: sql.Composed, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]

    # Document profiles
    def get_current_profile(self, document_source: str) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT profile_id, document_source, source_sha256, extraction_sha256, "
            "extraction_version, profile_json, profile_schema_version, profile_status, "
            "is_current, generation_run_id, created_at, updated_at "
            "FROM {} WHERE document_source = %s AND is_current = TRUE"
        ).format(self._table("km_document_profiles"))
        return self._one(query, (document_source,))

    def get_profile(self, profile_id: UUID) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT profile_id, document_source, source_sha256, extraction_sha256, "
            "extraction_version, profile_json, profile_schema_version, profile_status, "
            "is_current, generation_run_id, created_at, updated_at "
            "FROM {} WHERE profile_id = %s"
        ).format(self._table("km_document_profiles"))
        return self._one(query, (profile_id,))

    def insert_profile(
        self,
        *,
        profile_id: UUID,
        document_source: str,
        source_sha256: str,
        extraction_sha256: str,
        extraction_version: str,
        profile_json: dict[str, Any],
        profile_schema_version: str,
        profile_status: str,
        is_current: bool = True,
        generation_run_id: UUID | None = None,
    ) -> None:
        """Insert one profile; database constraints remain authoritative."""
        query = sql.SQL(
            "INSERT INTO {} (profile_id, document_source, source_sha256, extraction_sha256, "
            "extraction_version, profile_json, profile_schema_version, profile_status, "
            "is_current, generation_run_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        ).format(self._table("km_document_profiles"))
        with self.conn.cursor() as cur:
            cur.execute(
                query,
                (profile_id, document_source, source_sha256, extraction_sha256,
                 extraction_version, Jsonb(profile_json), profile_schema_version,
                 profile_status, is_current, generation_run_id),
            )

    def supersede_current_profiles(self, document_source: str) -> int:
        """Mark current profiles historical inside the caller's transaction."""
        query = sql.SQL(
            "UPDATE {} SET is_current = FALSE, updated_at = now() "
            "WHERE document_source = %s AND is_current = TRUE"
        ).format(self._table("km_document_profiles"))
        with self.conn.cursor() as cur:
            cur.execute(query, (document_source,))
            return cur.rowcount

    # Passages
    def get_passages(self, profile_id: UUID) -> list[dict[str, Any]]:
        query = sql.SQL(
            "SELECT passage_id, profile_id, passage_reference, physical_page, start_offset, "
            "end_offset, source_text, passage_sha256, chunk_locator, created_at "
            "FROM {} WHERE profile_id = %s ORDER BY physical_page NULLS LAST, start_offset, passage_id"
        ).format(self._table("km_passages"))
        return self._all(query, (profile_id,))

    def get_passage(self, passage_id: UUID) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT passage_id, profile_id, passage_reference, physical_page, start_offset, "
            "end_offset, source_text, passage_sha256, chunk_locator, created_at "
            "FROM {} WHERE passage_id = %s"
        ).format(self._table("km_passages"))
        return self._one(query, (passage_id,))

    def get_passage_by_reference(
        self, profile_id: UUID, passage_reference: str
    ) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT passage_id, profile_id, passage_reference, physical_page, start_offset, "
            "end_offset, source_text, passage_sha256, chunk_locator, created_at "
            "FROM {} WHERE profile_id = %s AND passage_reference = %s"
        ).format(self._table("km_passages"))
        return self._one(query, (profile_id, passage_reference))

    def insert_passage(
        self,
        *,
        passage_id: UUID,
        profile_id: UUID,
        passage_reference: str,
        start_offset: int,
        end_offset: int,
        source_text: str,
        passage_sha256: str,
        physical_page: int | None = None,
        chunk_locator: dict[str, Any] | None = None,
    ) -> None:
        """Insert one passage without committing the caller's transaction."""
        query = sql.SQL(
            "INSERT INTO {} (passage_id, profile_id, passage_reference, physical_page, "
            "start_offset, end_offset, source_text, passage_sha256, chunk_locator) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        ).format(self._table("km_passages"))
        with self.conn.cursor() as cur:
            cur.execute(
                query,
                (passage_id, profile_id, passage_reference, physical_page, start_offset,
                 end_offset, source_text, passage_sha256,
                 Jsonb(chunk_locator) if chunk_locator is not None else None),
            )

    def update_passage_locator(
        self,
        *,
        profile_id: UUID,
        passage_id: UUID,
        chunk_locator: dict[str, Any] | None,
    ) -> int:
        """Refresh a non-authoritative chunk locator without changing passage identity."""
        query = sql.SQL(
            "UPDATE {} SET chunk_locator = %s WHERE profile_id = %s AND passage_id = %s"
        ).format(self._table("km_passages"))
        with self.conn.cursor() as cur:
            cur.execute(
                query,
                (Jsonb(chunk_locator) if chunk_locator is not None else None, profile_id, passage_id),
            )
            return cur.rowcount

    # Relationships
    def get_relationship(
        self, relationship_id: UUID, *, include_rejected: bool = False
    ) -> dict[str, Any] | None:
        predicate = "relationship_id = %s"
        if not include_rejected:
            predicate += " AND curation_status <> 'REJECTED'"
        query = sql.SQL(
            "SELECT relationship_id, source_document, target_document, source_profile_id, "
            "target_profile_id, label, relationship_type, directionality, explanation, "
            "curation_status, evidence_status, original_proposal, origin_reference, "
            "generation_run_id, revision, created_at, updated_at FROM {} WHERE " + predicate
        ).format(self._table("km_relationships"))
        return self._one(query, (relationship_id,))

    def list_relationships(
        self,
        document_sources: Iterable[str],
        *,
        include_rejected: bool = False,
    ) -> list[dict[str, Any]]:
        sources = tuple(dict.fromkeys(document_sources))
        if not sources:
            return []
        predicate = "(source_document = ANY(%s::text[]) OR target_document = ANY(%s::text[]))"
        if not include_rejected:
            predicate += " AND curation_status <> 'REJECTED'"
        query = sql.SQL(
            "SELECT relationship_id, source_document, target_document, source_profile_id, "
            "target_profile_id, label, relationship_type, directionality, explanation, "
            "curation_status, evidence_status, original_proposal, origin_reference, "
            "generation_run_id, revision, created_at, updated_at FROM {} WHERE " + predicate +
            " ORDER BY source_document, target_document, relationship_id"
        ).format(self._table("km_relationships"))
        return self._all(query, (list(sources), list(sources)))

    def get_relationship_evidence(self, relationship_id: UUID) -> list[dict[str, Any]]:
        query = sql.SQL(
            "SELECT e.relationship_id, e.passage_id, e.evidence_role, e.display_order, "
            "e.created_at, p.profile_id, p.passage_reference, p.physical_page, "
            "p.start_offset, p.end_offset, p.source_text, p.passage_sha256, p.chunk_locator "
            "FROM {} e JOIN {} p ON p.passage_id = e.passage_id "
            "WHERE e.relationship_id = %s ORDER BY e.evidence_role, e.display_order, e.passage_id"
        ).format(self._table("km_relationship_evidence"), self._table("km_passages"))
        return self._all(query, (relationship_id,))

    def get_curation_history(self, relationship_id: UUID) -> list[dict[str, Any]]:
        query = sql.SQL(
            "SELECT curation_id, relationship_id, revision, action, previous_status, "
            "new_status, previous_values, new_values, notes, created_at "
            "FROM {} WHERE relationship_id = %s ORDER BY revision, created_at, curation_id"
        ).format(self._table("km_curation_history"))
        return self._all(query, (relationship_id,))

    # Generation runs
    def get_generation_run(self, run_id: UUID) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT run_id, run_type, run_status, model_name, model_digest, prompt_version, "
            "settings_json, statistics_json, error_summary, started_at, completed_at "
            "FROM {} WHERE run_id = %s"
        ).format(self._table("km_generation_runs"))
        return self._one(query, (run_id,))

    def get_active_generation_run(self) -> dict[str, Any] | None:
        query = sql.SQL(
            "SELECT run_id, run_type, run_status, model_name, model_digest, prompt_version, "
            "settings_json, statistics_json, error_summary, started_at, completed_at "
            "FROM {} WHERE run_status IN ('PENDING', 'RUNNING') ORDER BY started_at DESC NULLS LAST, run_id LIMIT 1"
        ).format(self._table("km_generation_runs"))
        return self._one(query, ())

    def insert_generation_run(
        self,
        *,
        run_id: UUID,
        run_type: str,
        run_status: str,
        settings_json: dict[str, Any] | None = None,
        statistics_json: dict[str, Any] | None = None,
        model_name: str | None = None,
        model_digest: str | None = None,
        prompt_version: str | None = None,
    ) -> None:
        query = sql.SQL(
            "INSERT INTO {} (run_id, run_type, run_status, model_name, model_digest, "
            "prompt_version, settings_json, statistics_json) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
        ).format(self._table("km_generation_runs"))
        with self.conn.cursor() as cur:
            cur.execute(
                query,
                (run_id, run_type, run_status, model_name, model_digest, prompt_version,
                 Jsonb(settings_json or {}), Jsonb(statistics_json or {})),
            )

    def update_generation_run(
        self,
        run_id: UUID,
        *,
        run_status: str,
        statistics_json: dict[str, Any] | None = None,
        error_summary: str | None = None,
        completed_at: Any | None = None,
    ) -> None:
        query = sql.SQL(
            "UPDATE {} SET run_status = %s, statistics_json = COALESCE(%s, statistics_json), "
            "error_summary = %s, completed_at = %s WHERE run_id = %s"
        ).format(self._table("km_generation_runs"))
        with self.conn.cursor() as cur:
            cur.execute(
                query,
                (run_status, Jsonb(statistics_json) if statistics_json is not None else None,
                 error_summary, completed_at, run_id),
            )

