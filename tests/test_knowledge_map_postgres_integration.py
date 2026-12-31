"""Opt-in PostgreSQL integration test for KnowledgeMapRepository.

Normal unit-test runs skip this module. Manual execution requires the explicit
KNOWLEDGE_MAP_POSTGRES_INTEGRATION=1 opt-in and targets only the named temporary
database. Authentication is delegated to libpq's configured secure mechanism;
this module never accepts, reads, or logs a password.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app.knowledge_map.repository import KnowledgeMapRepository


TEMP_DATABASE = "rag_local_phase1843_test_20261230"
PG_HOST = "192.168.70.128"
PG_PORT = 5432
PG_ADMIN_USER = "postgres"
APP_ROLE = "rag_local_app"

pytestmark = pytest.mark.skipif(
    os.environ.get("KNOWLEDGE_MAP_POSTGRES_INTEGRATION") != "1",
    reason="Set KNOWLEDGE_MAP_POSTGRES_INTEGRATION=1 to opt in to the isolated PostgreSQL test.",
)


def _connect(*, autocommit: bool = False) -> psycopg.Connection:
    """Connect only to the fixed temporary rehearsal database, without a password argument."""
    conn = psycopg.connect(
        host=PG_HOST,
        port=PG_PORT,
        dbname=TEMP_DATABASE,
        user=PG_ADMIN_USER,
        connect_timeout=5,
    )
    conn.autocommit = autocommit
    return conn


def _assert_fixture_absent(observer: psycopg.Connection, ids: dict[str, object]) -> None:
    checks = (
        ("km_generation_runs", "run_id", ids["run_id"]),
        ("km_document_profiles", "profile_id", ids["profile_a"]),
        ("km_document_profiles", "profile_id", ids["profile_b"]),
        ("km_passages", "passage_id", ids["passage_a"]),
        ("km_passages", "passage_id", ids["passage_b"]),
        ("km_relationships", "relationship_id", ids["relationship_visible"]),
        ("km_relationships", "relationship_id", ids["relationship_rejected"]),
        ("km_relationships", "relationship_id", ids["relationship_out_of_scope"]),
        ("km_relationship_evidence", "relationship_id", ids["relationship_visible"]),
        ("km_curation_history", "relationship_id", ids["relationship_visible"]),
    )
    with observer.cursor() as cur:
        for table, column, value in checks:
            cur.execute(
                f"SELECT EXISTS (SELECT 1 FROM rag_local.{table} WHERE {column} = %s)",
                (value,),
            )
            assert cur.fetchone()[0] is False, f"Synthetic row remained in {table}"


def test_repository_round_trip_and_transaction_isolation():
    ids = {
        "run_id": uuid4(),
        "profile_a": uuid4(),
        "profile_b": uuid4(),
        "passage_a": uuid4(),
        "passage_b": uuid4(),
        "relationship_visible": uuid4(),
        "relationship_rejected": uuid4(),
        "relationship_out_of_scope": uuid4(),
        "curation_id": uuid4(),
    }

    # The observer is a separate committed-session view. It must not see the
    # primary transaction's inserts before rollback and must see none afterward.
    with _connect(autocommit=True) as observer:
        with _connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_database()")
                    assert cur.fetchone()[0] == TEMP_DATABASE

                    # Read existing source keys only; no document row is changed.
                    cur.execute(
                        "SELECT source FROM rag_local.documents ORDER BY source LIMIT 5"
                    )
                    sources = [row[0] for row in cur.fetchall()]
                    assert len(sources) == 5, "Expected five existing document keys for FK fixtures"

                    cur.execute("SET LOCAL ROLE rag_local_app")
                    cur.execute("SELECT current_user")
                    assert cur.fetchone()[0] == APP_ROLE

                repo = KnowledgeMapRepository(conn, schema="rag_local")
                source_a, source_b, source_c, source_d, source_e = sources

                # Exercise real repository writes and reads for runs, profiles,
                # and passages. Profiles are historical (is_current=false) so
                # existing current-profile uniqueness is never disturbed.
                repo.insert_generation_run(
                    run_id=ids["run_id"],
                    run_type="generate",
                    run_status="COMPLETED",
                    settings_json={"synthetic_integration_test": True},
                    statistics_json={"fixture": "rollback-only"},
                )
                run = repo.get_generation_run(ids["run_id"])
                assert run is not None and run["run_id"] == ids["run_id"]
                assert run["run_status"] == "COMPLETED"

                for key, source in (("profile_a", source_a), ("profile_b", source_b)):
                    repo.insert_profile(
                        profile_id=ids[key],
                        document_source=source,
                        source_sha256="a" * 64,
                        extraction_sha256="b" * 64,
                        extraction_version="integration-test-v1",
                        profile_json={"synthetic_integration_test": True},
                        profile_schema_version="integration-test-v1",
                        profile_status="Ready",
                        is_current=False,
                        generation_run_id=ids["run_id"],
                    )
                    profile = repo.get_profile(ids[key])
                    assert profile is not None and profile["profile_id"] == ids[key]
                    assert profile["document_source"] == source
                    assert profile["is_current"] is False

                repo.insert_passage(
                    passage_id=ids["passage_a"],
                    profile_id=ids["profile_a"],
                    passage_reference="synthetic-source-evidence",
                    physical_page=1,
                    start_offset=0,
                    end_offset=21,
                    source_text="synthetic source text",
                    passage_sha256="c" * 64,
                )
                repo.insert_passage(
                    passage_id=ids["passage_b"],
                    profile_id=ids["profile_b"],
                    passage_reference="synthetic-target-evidence",
                    physical_page=2,
                    start_offset=0,
                    end_offset=21,
                    source_text="synthetic target text",
                    passage_sha256="d" * 64,
                )
                assert [p["passage_id"] for p in repo.get_passages(ids["profile_a"])] == [
                    ids["passage_a"]
                ]
                assert repo.get_passage(ids["passage_a"])["passage_id"] == ids["passage_a"]
                assert repo.get_passage_by_reference(
                    ids["profile_b"], "synthetic-target-evidence"
                )["passage_id"] == ids["passage_b"]

                now = datetime.now(timezone.utc)
                relationship_rows = (
                    (
                        ids["relationship_visible"], source_a, source_b,
                        ids["profile_a"], ids["profile_b"], "visible fixture",
                    ),
                    (
                        ids["relationship_rejected"], source_a, source_c,
                        None, None, "rejected fixture",
                    ),
                    (
                        ids["relationship_out_of_scope"], source_d, source_e,
                        None, None, "out of scope fixture",
                    ),
                )
                with conn.cursor() as cur:
                    for relationship_id, source, target, profile_source, profile_target, label in relationship_rows:
                        status = (
                            "REJECTED"
                            if relationship_id == ids["relationship_rejected"]
                            else "AI_PROPOSED"
                        )
                        cur.execute(
                            "INSERT INTO rag_local.km_relationships "
                            "(relationship_id, source_document, target_document, "
                            "source_profile_id, target_profile_id, label, relationship_type, "
                            "directionality, explanation, curation_status, evidence_status, "
                            "original_proposal, origin_reference, generation_run_id, revision) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                            (
                                relationship_id, source, target, profile_source, profile_target,
                                label, "integration_fixture", "DIRECTIONAL", "synthetic test row",
                                status, "UNVERIFIED", Jsonb({"synthetic": True}),
                                f"test:{relationship_id}", ids["run_id"], 1,
                            ),
                        )

                    cur.execute(
                        "INSERT INTO rag_local.km_relationship_evidence "
                        "(relationship_id, passage_id, evidence_role, display_order) "
                        "VALUES (%s, %s, 'source', 0), (%s, %s, 'target', 0)",
                        (
                            ids["relationship_visible"], ids["passage_a"],
                            ids["relationship_visible"], ids["passage_b"],
                        ),
                    )
                    cur.execute(
                        "INSERT INTO rag_local.km_curation_history "
                        "(curation_id, relationship_id, revision, action, previous_status, "
                        "new_status, previous_values, new_values, notes) "
                        "VALUES (%s, %s, 1, 'INTEGRATION_TEST', NULL, 'AI_PROPOSED', NULL, %s, %s)",
                        (
                            ids["curation_id"], ids["relationship_visible"],
                            Jsonb({"synthetic": True}), "rollback-only integration fixture",
                        ),
                    )
                    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")

                visible = repo.get_relationship(ids["relationship_visible"])
                assert visible is not None and visible["relationship_id"] == ids["relationship_visible"]
                assert repo.get_relationship(ids["relationship_rejected"]) is None
                assert repo.get_relationship(
                    ids["relationship_rejected"], include_rejected=True
                )["relationship_id"] == ids["relationship_rejected"]

                scoped = repo.list_relationships([source_a])
                scoped_ids = {row["relationship_id"] for row in scoped}
                assert ids["relationship_visible"] in scoped_ids
                assert ids["relationship_rejected"] not in scoped_ids
                assert ids["relationship_out_of_scope"] not in scoped_ids

                scoped_with_rejected = repo.list_relationships(
                    [source_a], include_rejected=True
                )
                expanded_ids = {row["relationship_id"] for row in scoped_with_rejected}
                assert ids["relationship_visible"] in expanded_ids
                assert ids["relationship_rejected"] in expanded_ids
                assert ids["relationship_out_of_scope"] not in expanded_ids

                evidence = repo.get_relationship_evidence(ids["relationship_visible"])
                assert {row["passage_id"] for row in evidence} == {
                    ids["passage_a"], ids["passage_b"]
                }
                history = repo.get_curation_history(ids["relationship_visible"])
                assert len(history) == 1
                assert history[0]["curation_id"] == ids["curation_id"]

                # A second committed connection cannot observe uncommitted rows.
                _assert_fixture_absent(observer, ids)
            finally:
                # Rollback runs after success and after any assertion/SQL error.
                conn.rollback()
                _assert_fixture_absent(observer, ids)
