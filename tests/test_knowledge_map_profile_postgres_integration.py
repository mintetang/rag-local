"""Opt-in rollback-only integration test for profile publication and reuse."""

from __future__ import annotations

import os
from contextlib import contextmanager
from uuid import UUID

import pytest

from app.config import settings
from app.db import connect
from app.knowledge_map.intelligence import GenerationResult, PROFILE_PROMPT_VERSION
from app.knowledge_map.service import KnowledgeMapDocumentIntelligence
from app.knowledge_map.source import KnowledgeMapDocumentSource


TEMP_DATABASE = "rag_local_phase1843_test_20261230"
APP_ROLE = "rag_local_app"

pytestmark = pytest.mark.skipif(
    os.environ.get("KNOWLEDGE_MAP_PROFILE_POSTGRES_INTEGRATION") != "1",
    reason="Set KNOWLEDGE_MAP_PROFILE_POSTGRES_INTEGRATION=1 to opt in.",
)


class _ExistingTransactionScope:
    """Let the service compose writes into the test-owned transaction."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *_):
        return False


class _MockProfiler:
    def __init__(self):
        self.calls = 0

    def generate(self, candidates):
        self.calls += 1
        reference = candidates[0].passage_reference
        text = candidates[0].source_text
        short_text = text[:240].strip() or "Indexed passage content"
        return GenerationResult(
            profile={
                "main_objective": {"statement": short_text, "evidence_refs": [reference]},
                "summary": {"statement": short_text, "evidence_refs": [reference]},
                "key_points": [
                    {"statement": short_text, "evidence_refs": [reference]}
                ],
                "keywords": [short_text[:40]],
            },
            analyzed_passages=candidates,
            omitted_references=(),
            estimated_input_tokens=100,
            output_tokens=50,
            attempts=1,
            elapsed_seconds=0.01,
            model_name="mock-integration-profiler",
            prompt_version=PROFILE_PROMPT_VERSION,
        )


def _assert_no_profiles(profile_ids: list[UUID]) -> None:
    if not profile_ids:
        return
    with connect() as observer:
        with observer.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM rag_local.km_document_profiles WHERE profile_id = ANY(%s)",
                (profile_ids,),
            )
            assert cur.fetchone()[0] == 0
            cur.execute(
                "SELECT count(*) FROM rag_local.km_passages WHERE profile_id = ANY(%s)",
                (profile_ids,),
            )
            assert cur.fetchone()[0] == 0


def test_profile_publish_reuse_history_coverage_and_rollback():
    assert settings.knowledge_map_enabled is True
    assert settings.pg_database == TEMP_DATABASE
    source = os.environ.get("KNOWLEDGE_MAP_TEST_DOCUMENT_SOURCE", "").strip()
    assert source, "Set KNOWLEDGE_MAP_TEST_DOCUMENT_SOURCE to a verified temporary-db document source."

    generated_profile_ids: list[UUID] = []
    with connect() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user, host(inet_server_addr())")
                database, role, server_address = cur.fetchone()
                # This identity check occurs before any writes.
                assert database == TEMP_DATABASE
                assert role == APP_ROLE
                assert server_address == "192.168.70.128"

            mock_profiler = _MockProfiler()
            service = KnowledgeMapDocumentIntelligence(
                source_service=KnowledgeMapDocumentSource(connection_factory=connect),
                profiler=mock_profiler,
                connection_factory=lambda: _ExistingTransactionScope(conn),
            )

            first = service.profile_document(source, force=True)
            generated_profile_ids.append(first.profile_id)
            assert first.result == "created"
            assert first.profile_json["coverage"]["status"] in {"FULL", "PARTIAL"}
            assert "notification" in first.profile_json["coverage"]
            assert mock_profiler.calls == 1

            reused = service.profile_document(source)
            assert reused.result == "reused"
            assert reused.profile_id == first.profile_id
            assert mock_profiler.calls == 1

            replacement = service.profile_document(source, force=True)
            generated_profile_ids.append(replacement.profile_id)
            assert replacement.result == "created"
            assert replacement.profile_id != first.profile_id
            assert mock_profiler.calls == 2

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT profile_id, is_current, profile_json->'coverage' "
                    "FROM rag_local.km_document_profiles WHERE profile_id = ANY(%s) ORDER BY created_at",
                    (generated_profile_ids,),
                )
                rows = cur.fetchall()
                assert len(rows) == 2
                assert rows[0][0] == first.profile_id and rows[0][1] is False
                assert rows[1][0] == replacement.profile_id and rows[1][1] is True
                assert all(isinstance(row[2], dict) for row in rows)

                cur.execute(
                    "SELECT count(*) FROM rag_local.km_document_profiles "
                    "WHERE document_source = %s AND is_current",
                    (source,),
                )
                assert cur.fetchone()[0] == 1

            # A separate committed connection cannot see the uncommitted profile rows.
            _assert_no_profiles(generated_profile_ids)
        finally:
            conn.rollback()

    # The same rows remain absent after the test-owned transaction rolls back.
    _assert_no_profiles(generated_profile_ids)
