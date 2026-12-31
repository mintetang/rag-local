# RAG Local — Phase 18.4.3.2 Data Model

**Date:** 2026-12-30  
**Status:** Approved design, reconstructed specification for Phase 18.4.3.4A  
**Scope:** Design and migration preparation only; no authority to execute production DDL/DML.

## A. Architecture and authority

This document consolidates the approved Phase 18.4.3.2 A–H design and subsequent explicit decisions: Option A (direct document source foreign keys) and Option B for evidence terminology (NO_EVIDENCE replaces NOT_APPLICABLE). It is reconstructed from the project discussion record and retained detailed design summary, not a verbatim export of the original discussion. Unresolved implementation details are identified below and must not be treated as approved decisions.

Use the existing PostgreSQL database `vectordb`, schema `rag_local`, on PostgreSQL 17.11. Add six relational tables only. Preserve the existing eight tables, their definitions, pgvector retrieval, original BYTEA storage, DOCX companion PDFs, citations, PWA and Hermes MCP. No new database for production, document UUID mapping table, embedding table, vector index or graph database. Temporary restore databases are separately authorized rehearsal infrastructure.

Existing document identity is `documents.source TEXT PRIMARY KEY`. Existing chunk identity is `document_chunks.chunk_id TEXT`; chunk IDs can survive rename but can be reused or replaced on reindex. Existing original file hashes are in `document_files.sha256`. Markdown originals remain filesystem-based. Category changes and renames can update timestamps without changing content; timestamps alone are not content versions.

## B. Physical table definitions

All table names below are qualified by `rag_local`. Types are the approved logical physical types, not executable SQL. PK implies NOT NULL. Explicitly optional fields are marked; other nullability, defaults and exact constraint names not specified in the approved record must be resolved during migration preparation, not assumed to be approved. UUID generation mechanism is not prescribed. Use TEXT with CHECK constraints for controlled statuses rather than PostgreSQL enum types.

### B1. km_generation_runs

| Column | Type | Purpose / key |
|---|---|---|
| run_id | UUID | PK |
| run_type | TEXT | generate / regenerate / import |
| run_status | TEXT | PENDING / RUNNING / COMPLETED / PARTIAL / FAILED / CANCELLED |
| model_name | TEXT | Model identity |
| model_digest | TEXT | Model version fingerprint |
| prompt_version | TEXT | Prompt version |
| settings_json | JSONB | Generation settings, sanitized |
| statistics_json | JSONB | Aggregate run statistics |
| error_summary | TEXT | Sanitized error information |
| started_at | TIMESTAMPTZ | Start time |
| completed_at | TIMESTAMPTZ | Completion time |

No raw confidential prompts, document contents or credentials in run metadata. Initial design retains aggregate statistics rather than a permanent selected-filename list; per-document tracking deferred. Preserve sanitized run metadata after document deletion. One active generation run globally is the subsequently approved lifecycle rule; enforcement mechanism remains open.

### B2. km_document_profiles

| Column | Type | Purpose / key |
|---|---|---|
| profile_id | UUID | PK |
| document_source | TEXT | FK documents.source, ON UPDATE CASCADE ON DELETE CASCADE |
| source_sha256 | TEXT | Original content fingerprint |
| extraction_sha256 | TEXT | Extracted content fingerprint |
| extraction_version | TEXT | Extraction implementation/version |
| profile_json | JSONB | Main objective, key points and evidence references |
| profile_schema_version | TEXT | Profile format version |
| profile_status | TEXT | Ready / Stale / Invalid (logical labels) |
| is_current | BOOLEAN | Current profile indicator |
| generation_run_id | UUID | Nullable FK km_generation_runs.run_id, ON DELETE SET NULL |
| created_at | TIMESTAMPTZ | Creation timestamp |
| updated_at | TIMESTAMPTZ | Update timestamp |

Historical profiles permitted. Partial unique index on document_source WHERE is_current ensures at most one current profile. Backend validates JSONB statements and evidence references. No separate statement table. Preserve POC main_objective and key_points structure, including statement, evidence_ids and key_point_id where present. Exact stored casing of profile status labels must be confirmed if not established in implementation documentation.

### B3. km_passages

| Column | Type | Purpose / key |
|---|---|---|
| passage_id | UUID | PK |
| profile_id | UUID | FK km_document_profiles.profile_id |
| passage_reference | TEXT | POC-compatible passage identifier |
| physical_page | INTEGER | Nullable physical page |
| start_offset | INTEGER | Start offset in extraction scope |
| end_offset | INTEGER | End offset in extraction scope |
| source_text | TEXT | Verified supporting excerpt |
| passage_sha256 | TEXT | Passage text fingerprint |
| chunk_locator | JSONB | Optional non-authoritative current chunk locator |
| created_at | TIMESTAMPTZ | Creation timestamp |

Unique (profile_id, passage_reference). Document identity and version inherited from profile. Retain supporting excerpts, not another complete original document. No hard FK to chunk_id. Deletion of owning profile must remove dependent passages under approved document deletion policy. Offset convention, normalization and exact locator schema remain implementation details.

### B4. km_relationships

| Column | Type | Purpose / key |
|---|---|---|
| relationship_id | UUID | Permanent PK |
| source_document | TEXT | FK documents.source, ON UPDATE CASCADE ON DELETE CASCADE |
| target_document | TEXT | FK documents.source, ON UPDATE CASCADE ON DELETE CASCADE |
| source_profile_id | UUID | FK km_document_profiles.profile_id; nullable for manual relationship |
| target_profile_id | UUID | FK km_document_profiles.profile_id; nullable for manual relationship |
| label | TEXT | Relationship label |
| relationship_type | TEXT | Relationship classification |
| directionality | TEXT | SYMMETRIC / DIRECTIONAL |
| explanation | TEXT | Relationship explanation |
| curation_status | TEXT | Independent human/AI decision status |
| evidence_status | TEXT | Independent evidence validity status |
| original_proposal | JSONB | Preserved original AI proposal |
| origin_reference | TEXT | Original proposal/import reference |
| generation_run_id | UUID | FK km_generation_runs.run_id |
| revision | INTEGER | Optimistic curation revision |
| created_at | TIMESTAMPTZ | Creation timestamp |
| updated_at | TIMESTAMPTZ | Update timestamp |

No self-relationships. Multiple distinct relationships between the same pair are allowed; no unique constraint on pair alone. Each non-null endpoint profile must belong to its corresponding document. Symmetric identity comparison is order-independent; directional identity preserves order. Relationship UUID survives rename and curation. Original proposal is not silently overwritten. Exact relationship_type vocabulary and run/profile FK actions outside document deletion remain unresolved.

### B5. km_relationship_evidence

| Column | Type | Purpose / key |
|---|---|---|
| relationship_id | UUID | FK km_relationships.relationship_id; part of PK |
| passage_id | UUID | FK km_passages.passage_id; part of PK |
| evidence_role | TEXT | source / target; part of PK |
| display_order | INTEGER | Evidence display order |
| created_at | TIMESTAMPTZ | Creation timestamp |

Composite PK (relationship_id, passage_id, evidence_role). Passage must belong to the profile for the corresponding endpoint and evidence role. Remove dependent links when relationship or passage is deleted. Evidence validity is not inferred merely from the existence of a link.

### B6. km_curation_history

| Column | Type | Purpose / key |
|---|---|---|
| curation_id | UUID | PK |
| relationship_id | UUID | FK km_relationships.relationship_id |
| revision | INTEGER | Associated relationship revision |
| action | TEXT | Curation action |
| previous_status | TEXT | Prior curation status |
| new_status | TEXT | Resulting curation status |
| previous_values | JSONB | Prior values |
| new_values | JSONB | Resulting values |
| notes | TEXT | Optional human note |
| created_at | TIMESTAMPTZ | Audit timestamp |

Current state remains in km_relationships. Update current state and insert history atomically; use optimistic revision checking. Delete history with its relationship under approved deletion policy. Exact action vocabulary, initial revision and uniqueness policy for history revisions remain to be specified.

## C. Identity, versioning and rename (Option A)

Use direct source FKs with ON UPDATE CASCADE; no dedicated document UUID. Rename is in-place, not delete/reinsert. Preserve relationship/profile UUIDs, curation and evidence when content is unchanged. Do not regenerate merely because filename/category changed. Relational cascades do not rewrite JSONB or free text. Resolve current endpoint names dynamically; the approved explanation approach uses `[[SOURCE_DOCUMENT]]` and `[[TARGET_DOCUMENT]]` tokens, rendered as current filename hyperlinks opening the existing document viewer in a separate browser tab. Original POC filenames may remain historical provenance. Exact handling of historical JSONB filenames and legacy explanations must be defined.

Three fingerprint levels: original source SHA256 (reuse existing file hash or calculate for Markdown), extraction SHA256 independent of filename/category, passage SHA256. Extraction version and scope must be sufficient to validate passage references. A chunk locator is a convenience only; reindex can reuse a chunk ID with changed text. Do not equate matching chunk ID with valid evidence.

## D. Evidence and curation

| Curation status | Meaning |
|---|---|
| AI_PROPOSED | AI proposal, not yet human curated |
| CONFIRMED | Human confirmed |
| MODIFIED | Human modified |
| USER_CREATED | Human created |
| REJECTED | Human rejected; excluded from default graph |

| Evidence status | Meaning / UI label |
|---|---|
| VALID | Verified against current content; Verified evidence |
| STALE | Content/version changed; Evidence outdated |
| UNVERIFIED | Evidence not verified; Evidence not verified |
| NO_EVIDENCE | No supporting evidence; No supporting evidence |

NO_EVIDENCE explicitly replaces NOT_APPLICABLE. Curation and evidence validity are independent. Human confirmation alone does not make evidence VALID. AI proposals lacking verified supporting evidence must not be published as active verified relationships; unsupported AI proposals must not enter the active graph as supported results. Manual relationships without evidence use NO_EVIDENCE; manual relationships with verified evidence may be VALID. Modification that invalidates support changes evidence to UNVERIFIED or NO_EVIDENCE as appropriate. Stale evidence preserves human decisions but is clearly marked. Evidence cards show current filename hyperlink, verified excerpt, physical page when available and passage/chunk reference. Preserve existing viewer behavior; highlighting is not required.

## E. Lifecycle and regeneration

| Event | Required behavior |
|---|---|
| New upload | No automatic LLM analysis; analyze on explicit generation |
| Rename | Cascade source FKs; no regeneration for unchanged content |
| Category change | Metadata only; reuse profile |
| Identical replacement | Check consistent file/index snapshot; reuse if fingerprints valid |
| Reindex, same extraction | Revalidate current locator; preserve verified evidence if still valid |
| Extraction version change | Revalidate extraction and passage references |
| TXT edit or changed PDF/DOCX | Compare fingerprints after existing file/index operations complete; mark affected profiles/evidence stale as appropriate |
| Failed upload/edit | Preserve existing compensating restore behavior; reassess actual resulting fingerprints |
| Delete document | Cascade its profiles/passages, relationships involving it, evidence links and associated curation history |

Deletion leaves unrelated profiles and relationships intact and retains sanitized aggregate run metadata. Reupload does not resurrect deleted curation. Backup retention is separate. Historical free text/JSONB in other records may retain references; the cascade policy is not a guarantee of comprehensive erasure.

Generation is explicit and scoped to selected documents. Reuse valid profiles, generate missing/stale profiles, discover relationships, resolve evidence, persist and display. Opening stored maps requires no LLM. Initial pairwise workload n(n-1)/2: 5 documents = 10 pairs; 10 = 45; 20 = 190; 30 = 435; 50 = 1225. Start with 5–10 documents as a testing recommendation, not a database cap. Candidate preselection deferred.

Regeneration: exact matching proposals reuse relationship UUID; rejected matches must not be silently reactivated. Similar but semantically different proposals become new candidates. Confirmed, modified and user-created relationships must not be silently overwritten. Changed content marks evidence stale; new distinct verified proposal receives new UUID. Compare endpoints, directionality, normalized semantic fields and evidence fingerprints deterministically. No automatic transfer of human decisions based only on semantic similarity. Matching against original versus modified proposal, normalization and concurrent deduplication remain open.

## F. Integrity, indexes and transaction boundaries

Required indexes (avoid redundant indexes already supplied by PK/unique constraints):

| Table | Index coverage |
|---|---|
| km_generation_runs | started_at, run_status |
| km_document_profiles | document_source; partial unique current profile per document |
| km_passages | profile_id; unique (profile_id, passage_reference) |
| km_relationships | source_document, target_document, source_profile_id, target_profile_id, curation_status |
| km_relationship_evidence | composite PK; passage_id |
| km_curation_history | relationship_id/revision |

Add necessary generation FK indexes as appropriate. Exact index names, composite ordering and redundant-index elimination are migration implementation choices. Enforce controlled statuses, no self-edge, one current profile, endpoint ownership, evidence role/profile consistency and referential integrity. SQL versus backend enforcement of cross-row and JSONB rules must be explicitly documented. Do not claim CHECK constraints alone can enforce cross-table conditions.

Subsequently approved Phase 18.4.3.3 transaction requirements: one active generation run globally initially; LLM work outside write transactions; consistent source/index snapshot; recheck fingerprints with appropriate locking before commit; atomic profile/passages, relationship/evidence and curation/history writes; reject stale or deleted inputs; preserve valid results on failure/cancel; optimistic revision conflict handling. Exact lock strategy and concurrency tests remain pending. Feature flag disabled during schema-only deployment; deletion/invalidation must still work when disabled once lifecycle integration exists.

## G. POC import and provenance

Accepted UI baseline: `semantic_knowledge_map_v7.html`. POC source artifacts include document manifest, curated_document_profiles.json, document_relationships.json, passage inventories and generation logs. The inspected prototype contains five documents, ten pair evaluations and eleven unique AI proposals, including multiple edges for a pair. POC IDs such as D1, D1-P01-S001 and REL-D1-D2-001 are artifact-local, not permanent production IDs.

Import only after separate approval. Match actual production filenames and source hashes, validate extraction scope and passage text/offsets, assign production UUIDs, preserve original IDs and generation provenance. Reuse valid profiles and relationships without LLM regeneration. Preserve model/digest/settings/prompt and available input fingerprints. Initial import limits reflect actual prototype (five profiles/documents, ten pair evaluations, up to eleven proposals), not production caps. AI_PROPOSED unless authentic curation export supports a different status. V7 curation export format `rag-local-relationship-curation-v1` includes relationship IDs, endpoints, label/type/explanation/direction/status and optional original_proposal; no saved authentic export was found in inspection. Do not invent curation or evidence for manual edges. Import must be repeatable/idempotent using artifact fingerprint/origin/provenance; exact storage and uniqueness mechanism remains open. Live POC document mapping and evidence equivalence have not been verified.

## H. Migration preparation and acceptance boundaries

Create order: generation_runs, document_profiles, passages, relationships, relationship_evidence, curation_history. Rollback reverse order; no unrestricted DROP CASCADE. Six additive tables, expected 14 rag_local tables if existing eight unchanged. Preserve all public schema objects as well. Use transactional DDL, bounded lock timeout, schema verification before commit and fail safely on conflicts. Guard rollback of populated tables; separate approval and backup required. No existing table changes. No runtime schema initialization during read-only inspection.

Phase 18.4.3.4A prepares up/down/verify/test SQL and report only. Phase 18.4.3.4B separately authorizes temporary restore and synthetic tests; 4C production deployment; 4D validated POC import and DB acceptance. Test creation, preservation, FK/status rejection, one current profile, multiple edges, self-edge rejection, rename/delete cascades, endpoint/evidence consistency, curation revision/history, failure atomicity, rollback and reapplication. Preserve Phase 15/16 and retrieval/citations; Hermes functional acceptance on Dashboard/Desktop only. No backend/frontend/API/MCP implementation authorized by this document.

### Open implementation decisions — do not silently promote to approved requirements

- Exact nullability/defaults, UUID generation, timestamp maintenance, status casing for profile/run types, relationship type and curation action vocabularies.
- FK actions for profile/run removal independent of document deletion; enforce endpoint consistency without breaking cascading rename/delete; SQL versus backend split.
- Hash canonicalization, extraction scope/version encoding, offset conventions, locator JSON shape, profile JSON schema and version validation.
- Consistent snapshot and locking across existing separate original-file/index operations; one-active-run enforcement, cancellation/retry and crash recovery.
- Deterministic regeneration identity, original versus modified proposal comparison, symmetric canonicalization, concurrent duplicate prevention.
- Run input fingerprints, selected scope and pair completion tracking for reproducibility/retry; aggregate-only initial design may not suffice; no new columns/tables authorized implicitly.
- Import artifact fingerprint storage, provenance completeness, idempotency and actual live document mapping.
- Curation revision initialization/history uniqueness and audit payload handling; historical filename references and privacy implications.
- Runtime role ownership/grants, feature flag implementation, exact index/constraint names and migration placement. Verify existing application role permissions; do not alter existing grants without authorization.

Codex should report any blocking ambiguity and propose the smallest compatible resolution for review. Static review is not executed SQL validation. No production changes are authorized.

### Source and reconstruction note

Basis: Phase 18.4.3.1 read-only schema/POC inspection; Phase 18.4.3.2 approved A–H design; explicit Option A and NO_EVIDENCE approvals on 2026-12-30; subsequent Phase 18.4.3.3 migration/lifecycle plan. The original full transcript was not recovered verbatim; the retained detailed project design record and retrieved approval summaries were used. This specification is a consolidated reconstruction, with later lifecycle requirements identified separately, and should be checked against any original local design artifact if one becomes available.
