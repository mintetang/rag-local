import os
from pathlib import Path
import re
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.config import Settings
from app.knowledge_map.repository import KnowledgeMapRepository


class KnowledgeMapFeatureFlagTests(unittest.TestCase):
    def test_flag_defaults_to_disabled(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(Settings(_env_file=None).knowledge_map_enabled)

    def test_flag_can_be_enabled_from_environment(self):
        with patch.dict(os.environ, {"KNOWLEDGE_MAP_ENABLED": "true"}, clear=True):
            self.assertTrue(Settings(_env_file=None).knowledge_map_enabled)

    def test_flag_can_be_explicitly_disabled_from_environment(self):
        with patch.dict(os.environ, {"KNOWLEDGE_MAP_ENABLED": "false"}, clear=True):
            self.assertFalse(Settings(_env_file=None).knowledge_map_enabled)


class KnowledgeMapRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.cursor = MagicMock()
        self.conn.cursor.return_value.__enter__.return_value = self.cursor
        self.repo = KnowledgeMapRepository(self.conn, schema="rag_local")

    def test_generation_run_insert_uses_bound_values_and_does_not_commit(self):
        run_id = uuid4()
        self.repo.insert_generation_run(
            run_id=run_id,
            run_type="generate",
            run_status="PENDING",
            settings_json={"scope": "selected"},
        )

        query, params = self.cursor.execute.call_args.args
        self.assertIn("INSERT INTO", str(query))
        self.assertEqual(params[0:3], (run_id, "generate", "PENDING"))
        self.assertEqual(self.conn.commit.call_count, 0)
        self.assertEqual(self.conn.rollback.call_count, 0)

    def test_profile_insert_does_not_commit(self):
        profile_id = uuid4()
        self.repo.insert_profile(
            profile_id=profile_id,
            document_source="doc.pdf",
            source_sha256="a" * 64,
            extraction_sha256="b" * 64,
            extraction_version="test-v1",
            profile_json={"summary": "test"},
            profile_schema_version="1",
            profile_status="Ready",
        )

        query, params = self.cursor.execute.call_args.args
        self.assertIn("INSERT INTO", str(query))
        self.assertEqual(params[0], profile_id)
        self.assertEqual(params[1], "doc.pdf")
        self.assertEqual(self.conn.commit.call_count, 0)

    def test_profile_reads_bind_document_and_uuid_keys(self):
        profile_id = uuid4()
        self.repo.get_current_profile("doc'; SELECT 1; --.pdf")
        current_query, current_params = self.cursor.execute.call_args.args
        self.assertIn("is_current = TRUE", str(current_query))
        self.assertEqual(current_params, ("doc'; SELECT 1; --.pdf",))
        self.assertNotIn("doc'; SELECT 1; --.pdf", str(current_query))

        self.repo.get_profile(profile_id)
        profile_query, profile_params = self.cursor.execute.call_args.args
        self.assertEqual(profile_params, (profile_id,))
        self.assertNotIn(str(profile_id), str(profile_query))

    def test_passage_reads_bind_profile_uuid_and_scoped_reference(self):
        profile_id = uuid4()
        passage_id = uuid4()
        self.repo.get_passages(profile_id)
        passages_query, passages_params = self.cursor.execute.call_args.args
        self.assertIn("ORDER BY physical_page", str(passages_query))
        self.assertEqual(passages_params, (profile_id,))

        self.repo.get_passage(passage_id)
        self.assertEqual(self.cursor.execute.call_args.args[1], (passage_id,))

        self.repo.get_passage_by_reference(profile_id, "page:2:quote:4")
        scoped_query, scoped_params = self.cursor.execute.call_args.args
        self.assertIn("profile_id = %s AND passage_reference = %s", str(scoped_query))
        self.assertEqual(scoped_params, (profile_id, "page:2:quote:4"))

    def test_passage_insert_preserves_uuid_values_and_does_not_commit(self):
        passage_id, profile_id = uuid4(), uuid4()
        self.repo.insert_passage(
            passage_id=passage_id,
            profile_id=profile_id,
            passage_reference="ref-1",
            start_offset=3,
            end_offset=7,
            source_text="text",
            passage_sha256="c" * 64,
        )
        query, params = self.cursor.execute.call_args.args
        self.assertIn("INSERT INTO", str(query))
        self.assertEqual(params[:2], (passage_id, profile_id))
        self.assertEqual(self.conn.commit.call_count, 0)

    def test_relationship_default_excludes_rejected_and_binds_uuid(self):
        relationship_id = uuid4()
        self.repo.get_relationship(relationship_id)
        query, params = self.cursor.execute.call_args.args
        self.assertIn("curation_status <> 'REJECTED'", str(query))
        self.assertEqual(params, (relationship_id,))

        self.repo.get_relationship(relationship_id, include_rejected=True)
        query, params = self.cursor.execute.call_args.args
        self.assertNotIn("curation_status <> 'REJECTED'", str(query))
        self.assertEqual(params, (relationship_id,))

    def test_relationship_document_scope_deduplicates_and_binds_scope(self):
        self.repo.list_relationships([])
        self.cursor.execute.assert_not_called()

        self.repo.list_relationships(["a.pdf", "b.pdf", "a.pdf"])
        query, params = self.cursor.execute.call_args.args
        self.assertIn("source_document = ANY(%s::text[])", str(query))
        self.assertIn("target_document = ANY(%s::text[])", str(query))
        self.assertIn("curation_status <> 'REJECTED'", str(query))
        self.assertEqual(params, (["a.pdf", "b.pdf"], ["a.pdf", "b.pdf"]))

    def test_evidence_and_curation_history_are_retrieved_by_relationship_uuid(self):
        relationship_id = uuid4()
        self.repo.get_relationship_evidence(relationship_id)
        evidence_query, evidence_params = self.cursor.execute.call_args.args
        self.assertIn("JOIN", str(evidence_query))
        self.assertIn("km_passages", str(evidence_query))
        self.assertEqual(evidence_params, (relationship_id,))

        self.repo.get_curation_history(relationship_id)
        history_query, history_params = self.cursor.execute.call_args.args
        self.assertIn("ORDER BY revision", str(history_query))
        self.assertEqual(history_params, (relationship_id,))

    def test_generation_run_reads_and_update_bind_uuid(self):
        run_id = uuid4()
        self.repo.get_generation_run(run_id)
        self.assertEqual(self.cursor.execute.call_args.args[1], (run_id,))

        self.repo.get_active_generation_run()
        active_query, active_params = self.cursor.execute.call_args.args
        self.assertIn("run_status IN ('PENDING', 'RUNNING')", str(active_query))
        self.assertEqual(active_params, ())

        self.repo.update_generation_run(run_id, run_status="COMPLETED")
        update_query, update_params = self.cursor.execute.call_args.args
        self.assertIn("UPDATE", str(update_query))
        self.assertEqual(update_params[-1], run_id)
        self.assertEqual(self.conn.commit.call_count, 0)


class KnowledgeMapMigrationStaticTests(unittest.TestCase):
    root = Path(__file__).parents[1]

    def test_up_migration_preflights_roles_and_expected_owner(self):
        up = (self.root / "phase_18_4_3_4_up.sql").read_text(encoding="utf-8")
        self.assertIn("current_user <> 'postgres'", up)
        self.assertIn("rolname = 'rag_local_app'", up)
        self.assertIn("pg_get_userbyid(c.relowner) <> 'postgres'", up)

    def test_grant_is_limited_to_exact_six_km_tables_and_four_crud_privileges(self):
        up = (self.root / "phase_18_4_3_4_up.sql").read_text(encoding="utf-8")
        match = re.search(
            r"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE\s+(.*?)\s+TO rag_local_app;",
            up,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        tables = re.findall(r"rag_local\.([a-z_]+)", match.group(1))
        self.assertEqual(set(tables), {
            "km_curation_history", "km_document_profiles", "km_generation_runs",
            "km_passages", "km_relationship_evidence", "km_relationships",
        })
        self.assertEqual(len(tables), 6)

        verify = (self.root / "phase_18_4_3_4_verify.sql").read_text(encoding="utf-8")
        self.assertIn("has_table_privilege", verify)
        self.assertIn("expected_owner", verify)

    def test_migration_guards_and_down_migration_remain_safe(self):
        up = (self.root / "phase_18_4_3_4_up.sql").read_text(encoding="utf-8")
        down = (self.root / "phase_18_4_3_4_down.sql").read_text(encoding="utf-8")
        self.assertIn("BEGIN;", up)
        self.assertIn("SET LOCAL lock_timeout = '5s'", up)
        self.assertIn("SET LOCAL statement_timeout = '60s'", up)
        self.assertIn("Preflight failed: expected existing rag_local tables are missing", up)
        self.assertIn("Preflight failed: found % of the six Knowledge Map tables", up)
        self.assertNotIn("ALTER TABLE rag_local.documents", up)
        self.assertNotRegex(down.upper(), r"DROP\s+TABLE\s+[^;]+\s+CASCADE")
        self.assertIn("ACCESS EXCLUSIVE MODE", down)
        self.assertIn("Rollback refused: rag_local.% contains % rows", down)
        self.assertIn("COMMIT;", down)


if __name__ == "__main__":
    unittest.main()
