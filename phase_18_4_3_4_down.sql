-- RAG Local Phase 18.4.3.4A — guarded Knowledge Map rollback (PREPARATION ONLY)
-- Review DECISIONS_FOR_REVIEW.md before execution. Never run on populated KM tables.
-- No DROP CASCADE is used. External dependencies cause a safe failure.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $rollback_guard$
DECLARE
    table_names text[] := ARRAY[
        'km_generation_runs', 'km_document_profiles', 'km_passages',
        'km_relationships', 'km_relationship_evidence', 'km_curation_history'
    ];
    present_count integer;
    table_name text;
    row_count bigint;
BEGIN
    SELECT count(*) INTO present_count
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'rag_local'
       AND c.relkind IN ('r', 'p')
       AND c.relname = ANY (table_names);

    IF present_count = 0 THEN
        RETURN;
    ELSIF present_count <> cardinality(table_names) THEN
        RAISE EXCEPTION 'Rollback refused: found only % of the six Knowledge Map tables', present_count;
    END IF;

    -- Block concurrent INSERT/UPDATE/DELETE between the emptiness check and
    -- DROP. lock_timeout bounds waiting; a timeout aborts the transaction safely.
    FOREACH table_name IN ARRAY table_names LOOP
        EXECUTE format('LOCK TABLE rag_local.%I IN ACCESS EXCLUSIVE MODE', table_name);
    END LOOP;

    FOREACH table_name IN ARRAY table_names LOOP
        EXECUTE format('SELECT count(*) FROM rag_local.%I', table_name) INTO row_count;
        IF row_count <> 0 THEN
            RAISE EXCEPTION 'Rollback refused: rag_local.% contains % rows', table_name, row_count;
        END IF;
    END LOOP;
END
$rollback_guard$;

-- Reverse dependency order. Plain DROP TABLE intentionally refuses unexpected
-- external dependencies; never expand this to DROP ... CASCADE.
DROP TABLE IF EXISTS rag_local.km_relationship_evidence;
DROP TABLE IF EXISTS rag_local.km_curation_history;
DROP TABLE IF EXISTS rag_local.km_relationships;
DROP TABLE IF EXISTS rag_local.km_passages;
DROP TABLE IF EXISTS rag_local.km_document_profiles;
DROP TABLE IF EXISTS rag_local.km_generation_runs;
DROP FUNCTION IF EXISTS rag_local.km_reassess_relationship_after_evidence_delete();
DROP FUNCTION IF EXISTS rag_local.km_validate_evidence_endpoint();

COMMIT;
