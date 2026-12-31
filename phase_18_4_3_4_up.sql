-- RAG Local Phase 18.4.3.4A — Knowledge Map additive schema (PREPARATION ONLY)
-- PostgreSQL 17.11 target. Review DECISIONS_FOR_REVIEW.md before execution.
-- This file has not been executed. It is not authorization to deploy.
-- Adds six tables, two schema-local trigger functions, and six-table app grants;
-- does not alter existing table definitions or grant app access elsewhere.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $preflight$
DECLARE
    missing_existing text;
    present_km integer;
    unexpected_km text;
    app_role_exists boolean;
BEGIN
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Preflight failed: migration must run as postgres; current role is %', current_user;
    END IF;

    SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_local_app')
      INTO app_role_exists;
    IF NOT app_role_exists THEN
        RAISE EXCEPTION 'Preflight failed: expected runtime role rag_local_app does not exist';
    END IF;

    SELECT string_agg(required.table_name, ', ' ORDER BY required.table_name)
      INTO missing_existing
      FROM (VALUES
          ('conversations'), ('document_categories'), ('document_chunks'),
          ('document_files'), ('document_search_history'), ('documents'),
          ('favorites'), ('messages')
      ) AS required(table_name)
     WHERE NOT EXISTS (
         SELECT 1
           FROM pg_class c
           JOIN pg_namespace n ON n.oid = c.relnamespace
          WHERE c.oid = to_regclass(format('%I.%I', 'rag_local', required.table_name))
            AND c.relkind IN ('r', 'p')
     );

    IF missing_existing IS NOT NULL THEN
        RAISE EXCEPTION 'Preflight failed: expected existing rag_local tables are missing: %', missing_existing;
    END IF;

    SELECT count(*) INTO present_km
      FROM (VALUES
          ('km_generation_runs'), ('km_document_profiles'), ('km_passages'),
          ('km_relationships'), ('km_relationship_evidence'), ('km_curation_history')
      ) AS expected(table_name)
     WHERE to_regclass(format('%I.%I', 'rag_local', expected.table_name)) IS NOT NULL;

    IF present_km <> 0 THEN
        RAISE EXCEPTION 'Preflight failed: found % of the six Knowledge Map tables; inspect for partial or prior deployment', present_km;
    END IF;

    SELECT string_agg(c.relname, ', ' ORDER BY c.relname)
      INTO unexpected_km
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'rag_local'
       AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
       AND left(c.relname, 3) = 'km_'
       AND c.relname NOT IN (
           'km_generation_runs', 'km_document_profiles', 'km_passages',
           'km_relationships', 'km_relationship_evidence', 'km_curation_history'
       );
    IF unexpected_km IS NOT NULL THEN
        RAISE EXCEPTION 'Preflight failed: unexpected Knowledge Map relations exist: %', unexpected_km;
    END IF;

    IF to_regprocedure('rag_local.km_validate_evidence_endpoint()') IS NOT NULL THEN
        RAISE EXCEPTION 'Preflight failed: trigger function already exists; inspect before proceeding';
    END IF;
    IF to_regprocedure('rag_local.km_reassess_relationship_after_evidence_delete()') IS NOT NULL THEN
        RAISE EXCEPTION 'Preflight failed: evidence reassessment function already exists; inspect before proceeding';
    END IF;
END
$preflight$;

CREATE TABLE rag_local.km_generation_runs (
    run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_type text NOT NULL
        CHECK (run_type IN ('generate', 'regenerate', 'import')),
    run_status text NOT NULL
        CHECK (run_status IN ('PENDING', 'RUNNING', 'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED')),
    model_name text,
    model_digest text,
    prompt_version text,
    settings_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    statistics_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    error_summary text,
    started_at timestamptz,
    completed_at timestamptz,
    CONSTRAINT km_generation_runs_completed_after_started_check
        CHECK (completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at)
);

CREATE INDEX km_generation_runs_started_at_idx
    ON rag_local.km_generation_runs (started_at DESC);
CREATE INDEX km_generation_runs_status_idx
    ON rag_local.km_generation_runs (run_status);
-- Constant-key partial uniqueness enforces at most one PENDING/RUNNING row total.
CREATE UNIQUE INDEX km_generation_runs_one_active_idx
    ON rag_local.km_generation_runs ((1))
    WHERE run_status IN ('PENDING', 'RUNNING');

CREATE TABLE rag_local.km_document_profiles (
    profile_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_source text NOT NULL,
    source_sha256 text NOT NULL
        CHECK (source_sha256 ~ '^[0-9A-Fa-f]{64}$'),
    extraction_sha256 text NOT NULL
        CHECK (extraction_sha256 ~ '^[0-9A-Fa-f]{64}$'),
    extraction_version text NOT NULL CHECK (length(btrim(extraction_version)) > 0),
    profile_json jsonb NOT NULL,
    profile_schema_version text NOT NULL CHECK (length(btrim(profile_schema_version)) > 0),
    profile_status text NOT NULL
        CHECK (profile_status IN ('Ready', 'Stale', 'Invalid')),
    is_current boolean NOT NULL DEFAULT true,
    generation_run_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT km_document_profiles_document_fkey
        FOREIGN KEY (document_source)
        REFERENCES rag_local.documents(source)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT km_document_profiles_generation_run_fkey
        FOREIGN KEY (generation_run_id)
        REFERENCES rag_local.km_generation_runs(run_id)
        ON DELETE SET NULL,
    -- Referenced by endpoint composite FKs to enforce profile/document ownership.
    CONSTRAINT km_document_profiles_id_document_key
        UNIQUE (profile_id, document_source)
);

CREATE INDEX km_document_profiles_document_source_idx
    ON rag_local.km_document_profiles (document_source);
CREATE INDEX km_document_profiles_generation_run_idx
    ON rag_local.km_document_profiles (generation_run_id);
CREATE UNIQUE INDEX km_document_profiles_one_current_idx
    ON rag_local.km_document_profiles (document_source)
    WHERE is_current;

CREATE TABLE rag_local.km_passages (
    passage_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL,
    passage_reference text NOT NULL CHECK (length(btrim(passage_reference)) > 0),
    physical_page integer,
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset integer NOT NULL CHECK (end_offset >= start_offset),
    source_text text NOT NULL CHECK (length(btrim(source_text)) > 0),
    passage_sha256 text NOT NULL
        CHECK (passage_sha256 ~ '^[0-9A-Fa-f]{64}$'),
    chunk_locator jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT km_passages_profile_fkey
        FOREIGN KEY (profile_id)
        REFERENCES rag_local.km_document_profiles(profile_id)
        ON DELETE CASCADE,
    CONSTRAINT km_passages_profile_reference_key
        UNIQUE (profile_id, passage_reference)
);
-- The unique index above also covers profile_id prefix lookups/FK checks.

CREATE TABLE rag_local.km_relationships (
    relationship_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_document text NOT NULL,
    target_document text NOT NULL,
    source_profile_id uuid,
    target_profile_id uuid,
    label text NOT NULL CHECK (length(btrim(label)) > 0),
    relationship_type text NOT NULL CHECK (length(btrim(relationship_type)) > 0),
    directionality text NOT NULL
        CHECK (directionality IN ('SYMMETRIC', 'DIRECTIONAL')),
    explanation text NOT NULL CHECK (length(btrim(explanation)) > 0),
    curation_status text NOT NULL
        CHECK (curation_status IN ('AI_PROPOSED', 'CONFIRMED', 'MODIFIED', 'USER_CREATED', 'REJECTED')),
    evidence_status text NOT NULL
        CHECK (evidence_status IN ('VALID', 'STALE', 'UNVERIFIED', 'NO_EVIDENCE')),
    original_proposal jsonb,
    origin_reference text,
    generation_run_id uuid,
    revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT km_relationships_not_self_check
        CHECK (source_document <> target_document),
    CONSTRAINT km_relationships_source_document_fkey
        FOREIGN KEY (source_document)
        REFERENCES rag_local.documents(source)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT km_relationships_target_document_fkey
        FOREIGN KEY (target_document)
        REFERENCES rag_local.documents(source)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT km_relationships_source_profile_owner_fkey
        FOREIGN KEY (source_profile_id, source_document)
        REFERENCES rag_local.km_document_profiles(profile_id, document_source)
        ON UPDATE CASCADE ON DELETE SET NULL (source_profile_id),
    CONSTRAINT km_relationships_target_profile_owner_fkey
        FOREIGN KEY (target_profile_id, target_document)
        REFERENCES rag_local.km_document_profiles(profile_id, document_source)
        ON UPDATE CASCADE ON DELETE SET NULL (target_profile_id),
    CONSTRAINT km_relationships_generation_run_fkey
        FOREIGN KEY (generation_run_id)
        REFERENCES rag_local.km_generation_runs(run_id)
        ON DELETE SET NULL
);

CREATE INDEX km_relationships_source_document_idx
    ON rag_local.km_relationships (source_document);
CREATE INDEX km_relationships_target_document_idx
    ON rag_local.km_relationships (target_document);
CREATE INDEX km_relationships_source_profile_idx
    ON rag_local.km_relationships (source_profile_id, source_document);
CREATE INDEX km_relationships_target_profile_idx
    ON rag_local.km_relationships (target_profile_id, target_document);
CREATE INDEX km_relationships_curation_status_idx
    ON rag_local.km_relationships (curation_status);
CREATE INDEX km_relationships_generation_run_idx
    ON rag_local.km_relationships (generation_run_id);

CREATE TABLE rag_local.km_relationship_evidence (
    relationship_id uuid NOT NULL,
    passage_id uuid NOT NULL,
    evidence_role text NOT NULL CHECK (evidence_role IN ('source', 'target')),
    display_order integer NOT NULL DEFAULT 0 CHECK (display_order >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT km_relationship_evidence_pkey
        PRIMARY KEY (relationship_id, passage_id, evidence_role),
    CONSTRAINT km_relationship_evidence_relationship_fkey
        FOREIGN KEY (relationship_id)
        REFERENCES rag_local.km_relationships(relationship_id)
        ON DELETE CASCADE,
    CONSTRAINT km_relationship_evidence_passage_fkey
        FOREIGN KEY (passage_id)
        REFERENCES rag_local.km_passages(passage_id)
        ON DELETE CASCADE
);
CREATE INDEX km_relationship_evidence_passage_idx
    ON rag_local.km_relationship_evidence (passage_id);

CREATE TABLE rag_local.km_curation_history (
    curation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    relationship_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    action text NOT NULL CHECK (length(btrim(action)) > 0),
    previous_status text
        CHECK (previous_status IS NULL OR previous_status IN ('AI_PROPOSED', 'CONFIRMED', 'MODIFIED', 'USER_CREATED', 'REJECTED')),
    new_status text NOT NULL
        CHECK (new_status IN ('AI_PROPOSED', 'CONFIRMED', 'MODIFIED', 'USER_CREATED', 'REJECTED')),
    previous_values jsonb,
    new_values jsonb NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT km_curation_history_relationship_fkey
        FOREIGN KEY (relationship_id)
        REFERENCES rag_local.km_relationships(relationship_id)
        ON DELETE CASCADE,
    CONSTRAINT km_curation_history_relationship_revision_key
        UNIQUE (relationship_id, revision)
);
-- The unique index above also supplies relationship_id/revision lookup coverage.

-- Deferred cross-table check: evidence passage must belong to the profile for
-- the endpoint named by evidence_role. FKs alone cannot express this rule.
CREATE FUNCTION rag_local.km_validate_evidence_endpoint()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
DECLARE
    v_relationship_id uuid;
    v_passage_id uuid;
    v_row record;
BEGIN
    IF TG_TABLE_NAME = 'km_relationship_evidence' THEN
        v_relationship_id := NEW.relationship_id;
        v_passage_id := NEW.passage_id;
    ELSIF TG_TABLE_NAME = 'km_relationships' THEN
        v_relationship_id := NEW.relationship_id;
        v_passage_id := NULL;
    ELSIF TG_TABLE_NAME = 'km_passages' THEN
        v_relationship_id := NULL;
        v_passage_id := NEW.passage_id;
    ELSE
        RAISE EXCEPTION 'Unexpected trigger table: %', TG_TABLE_NAME;
    END IF;

    FOR v_row IN
        SELECT e.relationship_id, e.passage_id, e.evidence_role,
               p.profile_id AS passage_profile_id,
               r.source_profile_id, r.target_profile_id
          FROM rag_local.km_relationship_evidence e
          JOIN rag_local.km_relationships r
            ON r.relationship_id = e.relationship_id
          JOIN rag_local.km_passages p
            ON p.passage_id = e.passage_id
         WHERE (v_relationship_id IS NULL OR e.relationship_id = v_relationship_id)
           AND (v_passage_id IS NULL OR e.passage_id = v_passage_id)
    LOOP
        IF v_row.evidence_role = 'source'
           AND (v_row.source_profile_id IS NULL OR v_row.source_profile_id <> v_row.passage_profile_id) THEN
            RAISE EXCEPTION 'Source evidence passage % does not belong to the relationship source profile', v_row.passage_id
                USING ERRCODE = '23514', CONSTRAINT = 'km_relationship_evidence_endpoint_profile_check';
        ELSIF v_row.evidence_role = 'target'
           AND (v_row.target_profile_id IS NULL OR v_row.target_profile_id <> v_row.passage_profile_id) THEN
            RAISE EXCEPTION 'Target evidence passage % does not belong to the relationship target profile', v_row.passage_id
                USING ERRCODE = '23514', CONSTRAINT = 'km_relationship_evidence_endpoint_profile_check';
        END IF;
    END LOOP;
    RETURN NULL;
END
$function$;

CREATE CONSTRAINT TRIGGER km_relationship_evidence_endpoint_ct
AFTER INSERT OR UPDATE ON rag_local.km_relationship_evidence
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION rag_local.km_validate_evidence_endpoint();

CREATE CONSTRAINT TRIGGER km_relationships_evidence_endpoint_ct
AFTER UPDATE ON rag_local.km_relationships
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION rag_local.km_validate_evidence_endpoint();

CREATE CONSTRAINT TRIGGER km_passages_evidence_endpoint_ct
AFTER UPDATE ON rag_local.km_passages
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION rag_local.km_validate_evidence_endpoint();

-- Removing passage evidence (including FK cascade from explicit profile deletion)
-- requires a final evidence-status reassessment. Human curation and relationship
-- identity are retained. The deferred trigger evaluates the committed row set.
CREATE FUNCTION rag_local.km_reassess_relationship_after_evidence_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    UPDATE rag_local.km_relationships r
       SET evidence_status = CASE
               WHEN EXISTS (
                   SELECT 1
                     FROM rag_local.km_relationship_evidence e
                    WHERE e.relationship_id = OLD.relationship_id
               ) THEN 'UNVERIFIED'
               ELSE 'NO_EVIDENCE'
           END,
           updated_at = now()
     WHERE r.relationship_id = OLD.relationship_id;
    RETURN NULL;
END
$function$;

CREATE CONSTRAINT TRIGGER km_relationship_evidence_reassess_after_delete_ct
AFTER DELETE ON rag_local.km_relationship_evidence
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION rag_local.km_reassess_relationship_after_evidence_delete();

-- The role preflight makes postgres the creator/owner. Assert that assumption
-- before granting runtime table privileges, without changing ownership.
DO $ownership_check$
DECLARE
    unexpected_owner text;
BEGIN
    SELECT string_agg(c.relname || ':' || pg_get_userbyid(c.relowner), ', ' ORDER BY c.relname)
      INTO unexpected_owner
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'rag_local'
       AND c.relname IN (
           'km_curation_history', 'km_document_profiles', 'km_generation_runs',
           'km_passages', 'km_relationship_evidence', 'km_relationships'
       )
       AND pg_get_userbyid(c.relowner) <> 'postgres';

    IF unexpected_owner IS NOT NULL THEN
        RAISE EXCEPTION 'Ownership check failed: expected postgres ownership; found %', unexpected_owner;
    END IF;
END
$ownership_check$;

-- Revision KM-DEP-001: grant the application role CRUD access to exactly the
-- six Knowledge Map tables. The production correction was applied manually
-- and verified; this keeps fresh/rehearsal deployments consistent.
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    rag_local.km_curation_history,
    rag_local.km_document_profiles,
    rag_local.km_generation_runs,
    rag_local.km_passages,
    rag_local.km_relationship_evidence,
    rag_local.km_relationships
TO rag_local_app;

COMMIT;
