# Phase 18.4.3.4A — Approved Implementation Decisions

Status: decisions A–F approved by the user on 2026-12-30. This memo replaces the previous proposal-only status. It applies to temporary database rehearsal only and does not authorize production deployment.

## A. Physical implementation proposals — accepted

- Accept the nullability, defaults, status casing, timestamp, UUID, offset and label/explanation proposals previously listed here and embodied by `phase_18_4_3_4_up.sql`.
- Controlled values use TEXT checks; run type uses `generate/regenerate/import`, run status is uppercase, profile status preserves `Ready/Stale/Invalid`, directionality is uppercase, curation/evidence statuses are uppercase, and evidence role is lowercase `source/target`.
- `relationship_type` and curation action remain nonempty text without a closed vocabulary because the approved design does not define one.
- `new_status` and `new_values` are required in history; previous state may be null for an initial event.
- UUID defaults use PostgreSQL 17 `gen_random_uuid()`; application/import code may supply a stable UUID.
- Timestamp maintenance remains caller-managed. Revision begins at 1.

## B. Profile deletion and evidence — accepted

- Normal regeneration retains historical profiles. It must not delete the prior profile merely to replace the current profile.
- Explicit profile deletion removes its passages and affected evidence links, while preserving relationship UUID and curation/history.
- A deferred evidence deletion trigger reassesses each affected relationship at transaction completion: `NO_EVIDENCE` when no evidence link remains, otherwise `UNVERIFIED` because remaining evidence requires reassessment.
- Document deletion continues to cascade incident relationships and their curation history under the approved deletion policy.

## C. SQL integrity enforcement — accepted

- Use composite foreign keys for endpoint/profile ownership and deferred triggers for evidence role/profile ownership.
- Enforce one current profile per document with a partial unique index and one `PENDING`/`RUNNING` generation run globally with a constant-key partial unique index.
- Interrupted-run recovery is deferred to backend integration. Database uniqueness prevents concurrent active rows but does not implement worker lease recovery.

## D. Curation history uniqueness — accepted

- Add `UNIQUE (relationship_id, revision)` to `km_curation_history`.
- Synthetic SQL includes a duplicate relationship/revision rejection case.

## E. Least-privilege permissions plan — prepared, not applied

| Role | Intended responsibility | Planned privileges |
|---|---|---|
| `postgres` | Administrative restore and migration operator for the temporary rehearsal; owns newly created objects in the rehearsal | Use existing administrative privileges only. No role attributes or grants are changed. Production ownership is not changed by this milestone. |
| `rag_local_app` | Runtime application role | `USAGE` on `rag_local`; `SELECT`, `INSERT`, `UPDATE`, `DELETE` on the six new tables when runtime integration is separately approved. No database/schema creation, DDL, ownership, `TRUNCATE`, `REFERENCES`, or `TRIGGER` privileges. No sequence privilege is needed. |

No `GRANT`, `REVOKE`, `ALTER ROLE`, ownership change or default-privilege change is included in the migration/rehearsal scripts. Verify actual temporary restore ownership and grants before any future runtime grant step. Trigger functions remain invoker-context and are not granted for direct calls; the application must have the relevant table DML privileges for trigger-side updates. Confirm this behavior in the temporary rehearsal.

## F. Temporary test database — accepted

The only allowed temporary database name is `rag_local_phase1843_test_20261230`. `phase_18_4_3_4_test.sql` requires this exact database name, refuses `vectordb`, and requires session GUC `rag_local.synthetic_test_mode=approved_temp_restore`. All synthetic test DML is enclosed in a transaction ending in `ROLLBACK`.

## Non-blocking implementation details retained from the approved model

The approved specification intentionally leaves these application/provenance details open; they do not change the additive table/constraint rehearsal. They must be resolved before production feature implementation where relevant:

- Relationship type and curation action vocabularies.
- Hash canonicalization, extraction scope/version representation, offset units/normalization, chunk locator JSON shape, and profile JSON schema/version validation.
- Deterministic proposal matching, symmetric endpoint canonicalization and concurrent semantic duplicate prevention.
- Run selected-scope/retry fingerprints, pair completion tracking, cancellation and crash recovery.
- Status transition authorization and evidence revalidation policy outside explicit profile deletion.
- Historical filename references in JSON/free text on rename, role ownership/grants for production, and feature-flag/backend lifecycle implementation.

The SQL does not claim to enforce profile JSON semantics, hashes against actual file content, evidence excerpt/offset correctness, human-curation preservation during regeneration, or API optimistic revision compare-and-swap. These remain backend responsibilities.

## Rehearsal boundary

This approval permits the Part 2 temporary database rehearsal only after the internal GO/NO-GO checks pass. It does not authorize production DDL/DML, production grants, POC import, frontend/backend/API/MCP work, or a production migration.
