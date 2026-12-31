-- RAG Local Phase 18.4.3.4A — synthetic constraint/lifecycle tests (PREPARATION ONLY)
-- NEVER run in this phase. For a separately approved Phase 18.4.3.4B temporary
-- restore rehearsal only, after applying up.sql there. This file writes synthetic
-- rows inside one transaction and ends with ROLLBACK.
-- Safety gate requires BOTH a dedicated database name and an externally supplied
-- session GUC. Example connection option (do not use against production):
--   PGOPTIONS='-c rag_local.synthetic_test_mode=approved_temp_restore'
-- The test database must be named exactly rag_local_phase1843_test_20261230.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $safety_gate$
BEGIN
    IF current_database() = 'vectordb'
       OR current_database() <> 'rag_local_phase1843_test_20261230'
       OR current_setting('rag_local.synthetic_test_mode', true) IS DISTINCT FROM 'approved_temp_restore' THEN
        RAISE EXCEPTION 'Synthetic KM tests refused: use only rag_local_phase1843_test_20261230 with the explicit session GUC';
    END IF;
    IF current_setting('server_version_num')::integer < 170000 THEN
        RAISE EXCEPTION 'Synthetic KM tests require PostgreSQL 17 or newer';
    END IF;
END
$safety_gate$;

DO $synthetic_tests$
DECLARE
    v_doc_a text := '__km_phase1843_test_a_' || gen_random_uuid()::text;
    v_doc_b text := '__km_phase1843_test_b_' || gen_random_uuid()::text;
    v_doc_c text := '__km_phase1843_test_c_' || gen_random_uuid()::text;
    v_doc_a_renamed text;
    v_run uuid := gen_random_uuid();
    v_run_fail uuid := gen_random_uuid();
    v_profile_a uuid := gen_random_uuid();
    v_profile_b uuid := gen_random_uuid();
    v_profile_c uuid := gen_random_uuid();
    v_profile_duplicate uuid := gen_random_uuid();
    v_passage_a uuid := gen_random_uuid();
    v_passage_b uuid := gen_random_uuid();
    v_relationship uuid := gen_random_uuid();
    v_relationship_2 uuid := gen_random_uuid();
    v_history uuid := gen_random_uuid();
    v_count bigint;
BEGIN
    -- Status checks, one-active-run invariant, and UUID/provenance setup.
    BEGIN
        INSERT INTO rag_local.km_generation_runs (run_type, run_status)
        VALUES ('generate', 'NOT_A_STATUS');
        RAISE EXCEPTION 'Expected invalid run status to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    INSERT INTO rag_local.km_generation_runs
        (run_id, run_type, run_status, started_at, settings_json, statistics_json)
    VALUES (v_run, 'generate', 'RUNNING', now(), '{}'::jsonb, '{}'::jsonb);

    BEGIN
        INSERT INTO rag_local.km_generation_runs (run_type, run_status)
        VALUES ('import', 'PENDING');
        RAISE EXCEPTION 'Expected second active run to be rejected';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;

    -- Add only synthetic document keys; baseline records are not changed.
    INSERT INTO rag_local.documents (source) VALUES (v_doc_a), (v_doc_b), (v_doc_c);

    INSERT INTO rag_local.km_document_profiles
        (profile_id, document_source, source_sha256, extraction_sha256,
         extraction_version, profile_json, profile_schema_version,
         profile_status, is_current, generation_run_id)
    VALUES
        (v_profile_a, v_doc_a, repeat('a', 64), repeat('b', 64), 'test-extract-v1',
         '{"main_objective":{"statement":"synthetic test"},"key_points":[]}'::jsonb,
         'test-profile-v1', 'Ready', true, v_run),
        (v_profile_b, v_doc_b, repeat('c', 64), repeat('d', 64), 'test-extract-v1',
         '{"main_objective":{"statement":"synthetic test"},"key_points":[]}'::jsonb,
         'test-profile-v1', 'Ready', true, v_run),
        (v_profile_c, v_doc_c, repeat('e', 64), repeat('f', 64), 'test-extract-v1',
         '{"main_objective":{"statement":"synthetic test"},"key_points":[]}'::jsonb,
         'test-profile-v1', 'Ready', true, v_run);

    BEGIN
        INSERT INTO rag_local.km_document_profiles
            (document_source, source_sha256, extraction_sha256, extraction_version,
             profile_json, profile_schema_version, profile_status, is_current)
        VALUES (v_doc_c, repeat('e', 64), repeat('f', 64), 'test-extract-v1',
                '{}'::jsonb, 'test-profile-v1', 'READY', false);
        RAISE EXCEPTION 'Expected invalid profile status casing to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO rag_local.km_document_profiles
            (profile_id, document_source, source_sha256, extraction_sha256,
             extraction_version, profile_json, profile_schema_version,
             profile_status, is_current)
        VALUES (v_profile_duplicate, v_doc_a, repeat('a', 64), repeat('b', 64),
                'test-extract-v1', '{}'::jsonb, 'test-profile-v1', 'Ready', true);
        RAISE EXCEPTION 'Expected duplicate current profile to be rejected';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;

    -- Historical profile is allowed, but it is not current.
    INSERT INTO rag_local.km_document_profiles
        (document_source, source_sha256, extraction_sha256, extraction_version,
         profile_json, profile_schema_version, profile_status, is_current)
    VALUES (v_doc_a, repeat('a', 64), repeat('b', 64), 'test-extract-v0',
            '{}'::jsonb, 'test-profile-v0', 'Stale', false);

    INSERT INTO rag_local.km_passages
        (passage_id, profile_id, passage_reference, physical_page,
         start_offset, end_offset, source_text, passage_sha256)
    VALUES
        (v_passage_a, v_profile_a, 'test-passage-a', 1, 0, 22,
         'synthetic source excerpt', repeat('1', 64)),
        (v_passage_b, v_profile_b, 'test-passage-b', NULL, 0, 22,
         'synthetic target excerpt', repeat('2', 64));

    -- Multiple distinct relationships for the same pair are explicitly allowed.
    INSERT INTO rag_local.km_relationships
        (relationship_id, source_document, target_document,
         source_profile_id, target_profile_id, label, relationship_type,
         directionality, explanation, curation_status, evidence_status,
         generation_run_id)
    VALUES
        (v_relationship, v_doc_a, v_doc_b, v_profile_a, v_profile_b,
         'test relationship one', 'test-type', 'DIRECTIONAL', 'synthetic test',
         'AI_PROPOSED', 'VALID', v_run),
        (v_relationship_2, v_doc_a, v_doc_b, v_profile_a, v_profile_b,
         'test relationship two', 'test-type', 'SYMMETRIC', 'synthetic test',
         'USER_CREATED', 'NO_EVIDENCE', NULL);

    SELECT count(*) INTO v_count
      FROM rag_local.km_relationships
     WHERE source_document = v_doc_a AND target_document = v_doc_b;
    IF v_count <> 2 THEN RAISE EXCEPTION 'Multiple relationships for one pair failed'; END IF;

    BEGIN
        INSERT INTO rag_local.km_relationships
            (source_document, target_document, label, relationship_type,
             directionality, explanation, curation_status, evidence_status)
        VALUES (v_doc_a, v_doc_a, 'self edge', 'test-type', 'DIRECTIONAL',
                'synthetic test', 'AI_PROPOSED', 'NO_EVIDENCE');
        RAISE EXCEPTION 'Expected self relationship to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO rag_local.km_relationships
            (source_document, target_document, label, relationship_type,
             directionality, explanation, curation_status, evidence_status)
        VALUES (v_doc_a, v_doc_c, 'bad curation status', 'test-type', 'DIRECTIONAL',
                'synthetic test', 'NOT_CURATED', 'NO_EVIDENCE');
        RAISE EXCEPTION 'Expected invalid curation status to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO rag_local.km_relationships
            (source_document, target_document, source_profile_id, target_profile_id,
             label, relationship_type, directionality, explanation,
             curation_status, evidence_status)
        VALUES (v_doc_a, v_doc_b, v_profile_b, v_profile_b,
                'wrong owner', 'test-type', 'DIRECTIONAL', 'synthetic test',
                'AI_PROPOSED', 'NO_EVIDENCE');
        RAISE EXCEPTION 'Expected endpoint/profile ownership mismatch to be rejected';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO rag_local.km_relationships
            (source_document, target_document, label, relationship_type,
             directionality, explanation, curation_status, evidence_status)
        VALUES (v_doc_a, v_doc_b, 'bad status', 'test-type', 'DIRECTIONAL',
                'synthetic test', 'AI_PROPOSED', 'NOT_APPLICABLE');
        RAISE EXCEPTION 'Expected obsolete NOT_APPLICABLE value to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    INSERT INTO rag_local.km_relationship_evidence
        (relationship_id, passage_id, evidence_role, display_order)
    VALUES (v_relationship, v_passage_a, 'source', 0),
           (v_relationship, v_passage_b, 'target', 0);

    BEGIN
        INSERT INTO rag_local.km_relationship_evidence
            (relationship_id, passage_id, evidence_role, display_order)
        VALUES (v_relationship, v_passage_a, 'middle', 1);
        RAISE EXCEPTION 'Expected invalid evidence role to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    -- Deferred cross-table constraint rejects evidence attached to the wrong side.
    BEGIN
        INSERT INTO rag_local.km_relationship_evidence
            (relationship_id, passage_id, evidence_role, display_order)
        VALUES (v_relationship, v_passage_b, 'source', 1);
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'Expected wrong-side evidence to be rejected';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    SET CONSTRAINTS ALL DEFERRED;

    -- Curation history records a revision and cascades with its relationship.
    INSERT INTO rag_local.km_curation_history
        (curation_id, relationship_id, revision, action,
         previous_status, new_status, previous_values, new_values, notes)
    VALUES (v_history, v_relationship, 2, 'test_action', 'AI_PROPOSED', 'CONFIRMED',
            '{"label":"test relationship one","curation_status":"AI_PROPOSED","revision":1}'::jsonb,
            '{"label":"test relationship one","curation_status":"CONFIRMED","revision":2}'::jsonb,
            'synthetic only');

    UPDATE rag_local.km_relationships
       SET curation_status = 'CONFIRMED', revision = 2
     WHERE relationship_id = v_relationship;

    BEGIN
        INSERT INTO rag_local.km_curation_history
            (relationship_id, revision, action, previous_status, new_status,
             previous_values, new_values)
        VALUES (v_relationship, 2, 'duplicate_revision', 'AI_PROPOSED', 'CONFIRMED',
                '{}'::jsonb, '{}'::jsonb);
        RAISE EXCEPTION 'Expected duplicate curation revision to be rejected';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;

    -- Rename compatibility: document source, profile owner, and relationship endpoints cascade.
    v_doc_a_renamed := v_doc_a || '_renamed';
    UPDATE rag_local.documents SET source = v_doc_a_renamed WHERE source = v_doc_a;
    SELECT count(*) INTO v_count
      FROM rag_local.km_document_profiles
     WHERE profile_id = v_profile_a AND document_source = v_doc_a_renamed;
    IF v_count <> 1 THEN RAISE EXCEPTION 'Document profile rename cascade failed'; END IF;
    SELECT count(*) INTO v_count
      FROM rag_local.km_relationships
     WHERE relationship_id IN (v_relationship, v_relationship_2)
       AND source_document = v_doc_a_renamed;
    IF v_count <> 2 THEN RAISE EXCEPTION 'Relationship rename cascade failed'; END IF;
    SET CONSTRAINTS ALL IMMEDIATE;
    SET CONSTRAINTS ALL DEFERRED;

    -- Explicit profile deletion removes affected evidence but keeps relationship
    -- UUID and human curation. Remaining target evidence requires reassessment.
    DELETE FROM rag_local.km_document_profiles WHERE profile_id = v_profile_a;
    SET CONSTRAINTS ALL IMMEDIATE;
    SELECT count(*) INTO v_count FROM rag_local.km_relationships
     WHERE relationship_id = v_relationship
       AND source_profile_id IS NULL
       AND curation_status = 'CONFIRMED'
       AND evidence_status = 'UNVERIFIED';
    IF v_count <> 1 THEN RAISE EXCEPTION 'Profile deletion did not preserve relationship/curation or mark remaining evidence UNVERIFIED'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_relationship_evidence
     WHERE relationship_id = v_relationship AND evidence_role = 'source';
    IF v_count <> 0 THEN RAISE EXCEPTION 'Source profile evidence was not removed'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_relationship_evidence
     WHERE relationship_id = v_relationship AND evidence_role = 'target';
    IF v_count <> 1 THEN RAISE EXCEPTION 'Remaining target evidence was removed unexpectedly'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_curation_history WHERE curation_id = v_history;
    IF v_count <> 1 THEN RAISE EXCEPTION 'Profile deletion did not preserve curation history'; END IF;
    SET CONSTRAINTS ALL DEFERRED;

    -- Removing the last remaining profile passage changes the status to
    -- NO_EVIDENCE at transaction completion, while retaining UUID and curation.
    DELETE FROM rag_local.km_document_profiles WHERE profile_id = v_profile_b;
    SET CONSTRAINTS ALL IMMEDIATE;
    SELECT count(*) INTO v_count FROM rag_local.km_relationships
     WHERE relationship_id = v_relationship
       AND target_profile_id IS NULL
       AND curation_status = 'CONFIRMED'
       AND evidence_status = 'NO_EVIDENCE';
    IF v_count <> 1 THEN RAISE EXCEPTION 'Last profile deletion did not preserve relationship/curation or set NO_EVIDENCE'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_relationship_evidence
     WHERE relationship_id = v_relationship;
    IF v_count <> 0 THEN RAISE EXCEPTION 'Evidence remained after both endpoint profiles were deleted'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_curation_history WHERE curation_id = v_history;
    IF v_count <> 1 THEN RAISE EXCEPTION 'Profile deletion removed curation history'; END IF;
    SET CONSTRAINTS ALL DEFERRED;

    -- Deleting the document still cascades incident relationships and history.
    DELETE FROM rag_local.documents WHERE source = v_doc_a_renamed;
    SELECT count(*) INTO v_count FROM rag_local.km_relationships
     WHERE relationship_id IN (v_relationship, v_relationship_2);
    IF v_count <> 0 THEN RAISE EXCEPTION 'Incident relationship delete cascade failed'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_curation_history WHERE curation_id = v_history;
    IF v_count <> 0 THEN RAISE EXCEPTION 'Document deletion did not cascade curation history'; END IF;
    SELECT count(*) INTO v_count FROM rag_local.km_document_profiles WHERE profile_id = v_profile_c;
    IF v_count <> 1 THEN RAISE EXCEPTION 'Unrelated profile was not preserved'; END IF;

    -- Run deletion detaches optional run references rather than deleting profiles.
    UPDATE rag_local.km_generation_runs SET run_status = 'COMPLETED', completed_at = now()
     WHERE run_id = v_run;
    DELETE FROM rag_local.km_generation_runs WHERE run_id = v_run;
    SELECT count(*) INTO v_count FROM rag_local.km_document_profiles
     WHERE profile_id = v_profile_c AND generation_run_id IS NULL;
    IF v_count <> 1 THEN RAISE EXCEPTION 'Generation run SET NULL behavior failed'; END IF;

    -- A caught transactional failure leaves no partial row.
    BEGIN
        INSERT INTO rag_local.km_generation_runs (run_id, run_type, run_status)
        VALUES (v_run_fail, 'generate', 'PENDING');
        RAISE EXCEPTION 'synthetic failure after insert';
    EXCEPTION WHEN raise_exception THEN NULL;
    END;
    SELECT count(*) INTO v_count FROM rag_local.km_generation_runs WHERE run_id = v_run_fail;
    IF v_count <> 0 THEN RAISE EXCEPTION 'Failed subtransaction retained a partial row'; END IF;

    -- Check successful test path did not accidentally retain the other synthetic document.
    SELECT count(*) INTO v_count FROM rag_local.documents WHERE source IN (v_doc_b, v_doc_c);
    IF v_count <> 2 THEN RAISE EXCEPTION 'Synthetic document setup was incomplete'; END IF;
END
$synthetic_tests$;

-- All synthetic rows, including surviving B/C test rows, are discarded.
-- Phase 18.4.3.4B rollback/reapplication rehearsal (separate approved invocation
-- on this temporary restore): (1) insert one clearly synthetic generation-run row
-- and commit it; (2) invoke down.sql and verify it refuses while preserving all
-- six tables and that row; (3) delete that synthetic row; (4) invoke down.sql and
-- verify all six tables are absent; (5) invoke up.sql and verify.sql and confirm
-- the six-table schema is recreated. Keep this sequence out of production.
ROLLBACK;
