-- RAG Local Phase 18.4.3.4A — read-only verification queries (PREPARATION ONLY)
-- Do not execute as part of this phase. Run in a separately approved 4B restore rehearsal.
-- This file contains SELECTs only and does not assert by modifying the database.

-- Connection identity and server compatibility.
SELECT current_database() AS database_name,
       current_schema() AS current_schema,
       current_user AS session_user,
       inet_server_addr() AS server_address,
       inet_server_port() AS server_port,
       current_setting('server_version') AS server_version,
       current_setting('server_version_num')::integer AS server_version_num;

-- Expected table inventory: eight existing baseline tables plus six KM tables.
WITH expected(table_name, table_kind) AS (
    VALUES
      ('conversations', 'existing'), ('document_categories', 'existing'),
      ('document_chunks', 'existing'), ('document_files', 'existing'),
      ('document_search_history', 'existing'), ('documents', 'existing'),
      ('favorites', 'existing'), ('messages', 'existing'),
      ('km_generation_runs', 'new'), ('km_document_profiles', 'new'),
      ('km_passages', 'new'), ('km_relationships', 'new'),
      ('km_relationship_evidence', 'new'), ('km_curation_history', 'new')
), actual AS (
    SELECT c.relname AS table_name
      FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'rag_local' AND c.relkind IN ('r', 'p')
)
SELECT e.table_kind, e.table_name,
       (a.table_name IS NOT NULL) AS present,
       count(*) OVER (PARTITION BY e.table_kind) AS expected_in_group
  FROM expected e LEFT JOIN actual a USING (table_name)
 ORDER BY e.table_kind, e.table_name;

-- Unexpected KM-prefixed tables (should be none beyond the six named above).
SELECT c.relname AS unexpected_km_table
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'rag_local'
   AND c.relkind IN ('r', 'p')
   AND c.relname LIKE 'km\_%' ESCAPE '\'
   AND c.relname NOT IN (
       'km_generation_runs', 'km_document_profiles', 'km_passages',
       'km_relationships', 'km_relationship_evidence', 'km_curation_history'
   )
 ORDER BY c.relname;

-- Full current column snapshot for all 14 expected tables. Compare the eight
-- existing-table rows with PHASE_18_4_3_4A_BASELINE.md during 4B review.
SELECT table_name, ordinal_position, column_name, data_type, udt_name,
       is_nullable, column_default
  FROM information_schema.columns
 WHERE table_schema = 'rag_local'
   AND table_name IN (
       'conversations', 'document_categories', 'document_chunks', 'document_files',
       'document_search_history', 'documents', 'favorites', 'messages',
       'km_generation_runs', 'km_document_profiles', 'km_passages',
       'km_relationships', 'km_relationship_evidence', 'km_curation_history'
   )
 ORDER BY table_name, ordinal_position;

-- Constraint definitions (including direct document FKs and delete/update actions).
SELECT t.relname AS table_name, con.conname AS constraint_name,
       con.contype AS constraint_type, pg_get_constraintdef(con.oid, true) AS definition,
       con.convalidated AS validated, con.condeferrable AS deferrable,
       con.condeferred AS initially_deferred
  FROM pg_constraint con
  JOIN pg_class t ON t.oid = con.conrelid
  JOIN pg_namespace n ON n.oid = t.relnamespace
 WHERE n.nspname = 'rag_local'
   AND t.relname LIKE 'km\_%' ESCAPE '\'
 ORDER BY t.relname, con.conname;

-- Indexes, including current-profile and one-active-run partial uniqueness.
SELECT t.relname AS table_name, i.relname AS index_name,
       x.indisprimary AS is_primary, x.indisunique AS is_unique,
       x.indisvalid AS is_valid, pg_get_indexdef(i.oid) AS definition
  FROM pg_index x
  JOIN pg_class t ON t.oid = x.indrelid
  JOIN pg_class i ON i.oid = x.indexrelid
  JOIN pg_namespace n ON n.oid = t.relnamespace
 WHERE n.nspname = 'rag_local'
   AND t.relname LIKE 'km\_%' ESCAPE '\'
 ORDER BY t.relname, i.relname;

-- Foreign key inventory, normalized actions, and deferrability.
SELECT child.relname AS child_table, con.conname AS fk_name,
       parent.relname AS parent_table,
       con.confupdtype AS update_action_code,
       con.confdeltype AS delete_action_code,
       con.condeferrable AS deferrable, con.condeferred AS initially_deferred,
       pg_get_constraintdef(con.oid, true) AS definition
  FROM pg_constraint con
  JOIN pg_class child ON child.oid = con.conrelid
  JOIN pg_class parent ON parent.oid = con.confrelid
  JOIN pg_namespace n ON n.oid = child.relnamespace
 WHERE con.contype = 'f' AND n.nspname = 'rag_local'
   AND child.relname LIKE 'km\_%' ESCAPE '\'
 ORDER BY child.relname, con.conname;

-- Deferred endpoint/evidence consistency triggers.
SELECT c.relname AS table_name, t.tgname AS trigger_name,
       t.tgenabled, t.tgdeferrable, t.tginitdeferred,
       pg_get_triggerdef(t.oid, true) AS definition
  FROM pg_trigger t
  JOIN pg_class c ON c.oid = t.tgrelid
  JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'rag_local'
   AND NOT t.tgisinternal
   AND t.tgname IN (
       'km_relationship_evidence_endpoint_ct',
       'km_relationships_evidence_endpoint_ct',
       'km_passages_evidence_endpoint_ct',
       'km_relationship_evidence_reassess_after_delete_ct'
   )
 ORDER BY c.relname, t.tgname;

-- Extension/function dependency check. PostgreSQL 17 provides gen_random_uuid;
-- no extension creation is part of this migration.
SELECT to_regprocedure('gen_random_uuid()') AS uuid_function,
       to_regprocedure('rag_local.km_validate_evidence_endpoint()') AS evidence_validator,
       to_regprocedure('rag_local.km_reassess_relationship_after_evidence_delete()') AS evidence_reassessment;

-- Existing-table preservation snapshot: structural inventory only; compare
-- column types/nullability/defaults, constraints and indexes above to baseline.
SELECT t.relname AS existing_table,
       pg_total_relation_size(t.oid) AS current_total_bytes,
       (SELECT count(*) FROM pg_attribute a
         WHERE a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped) AS column_count
  FROM pg_class t JOIN pg_namespace n ON n.oid = t.relnamespace
 WHERE n.nspname = 'rag_local' AND t.relkind = 'r'
   AND t.relname IN (
       'conversations', 'document_categories', 'document_chunks', 'document_files',
       'document_search_history', 'documents', 'favorites', 'messages'
   )
 ORDER BY t.relname;

-- KM-DEP-001 application table privileges: expect 24 rows, all true.
-- This is read-only and reports each table/privilege independently.
WITH km_tables(table_name) AS (
    VALUES
      ('km_curation_history'), ('km_document_profiles'),
      ('km_generation_runs'), ('km_passages'),
      ('km_relationship_evidence'), ('km_relationships')
), privileges(privilege_name) AS (
    VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE')
)
SELECT t.table_name,
       p.privilege_name,
       has_table_privilege(
           'rag_local_app',
           format('%I.%I', 'rag_local', t.table_name),
           p.privilege_name
       ) AS granted
  FROM km_tables t CROSS JOIN privileges p
 ORDER BY t.table_name, p.privilege_name;

-- KM-DEP-001 ownership: expect six rows, all owned by postgres.
WITH km_tables(table_name) AS (
    VALUES
      ('km_curation_history'), ('km_document_profiles'),
      ('km_generation_runs'), ('km_passages'),
      ('km_relationship_evidence'), ('km_relationships')
)
SELECT t.table_name,
       pg_get_userbyid(c.relowner) AS table_owner,
       pg_get_userbyid(c.relowner) = 'postgres' AS expected_owner
  FROM km_tables t
  LEFT JOIN pg_class c
    ON c.oid = to_regclass(format('%I.%I', 'rag_local', t.table_name))
 ORDER BY t.table_name;
