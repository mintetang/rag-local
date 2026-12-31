# RAG Local — Phase 18.4.3.4A Finalization and 18.4.3.4B Checkpoint

Date: 2026-12-30  
Scope: approved Phase 18.4.3.4A artifacts, final static review, and internal gate for the temporary 4B rehearsal

## Result

All six user decisions A–F are incorporated into the migration, tests, decision memo and permissions plan. Final static review passed. The internal checkpoint **BLOCKS Part 2 before any temporary database creation or SQL execution** because PostgreSQL server data-volume capacity could not be verified and secure `postgres` authentication is unavailable in this session.

**Part 1 (4A): PASS.**  
**Part 2 (4B): BLOCKED at preflight.** No production or temporary database changes were made. No SQL script was executed. The backup was read only to calculate SHA256; it was not changed, restored, or recreated.

## Artifacts

- [Up migration](</C:/Projects/rag-local/phase_18_4_3_4_up.sql>) — transactional additive DDL with bounded lock and statement timeouts.
- [Down migration](</C:/Projects/rag-local/phase_18_4_3_4_down.sql>) — refuses partial or populated schemas, locks all six tables before counting, and uses no `DROP CASCADE`.
- [Verification SQL](</C:/Projects/rag-local/phase_18_4_3_4_verify.sql>) — read-only schema, constraints, FK, index, trigger and existing-table inventory.
- [Synthetic test SQL](</C:/Projects/rag-local/phase_18_4_3_4_test.sql>) — exact database-name/session-GUC safety gate; all synthetic DML is in a transaction ending with `ROLLBACK`.
- [Approved decisions and permissions plan](</C:/Projects/rag-local/phase_18_4_3_4A/DECISIONS_FOR_REVIEW.md>).
- [Final report](</C:/Projects/rag-local/phase_18_4_3_4A_report.md>) — this document.

## Approved schema and changes

The up migration creates, in order:

1. `rag_local.km_generation_runs`
2. `rag_local.km_document_profiles`
3. `rag_local.km_passages`
4. `rag_local.km_relationships`
5. `rag_local.km_relationship_evidence`
6. `rag_local.km_curation_history`

It leaves all eight existing `rag_local` table definitions untouched. It uses direct `documents.source` references with `ON UPDATE CASCADE` and approved document deletion cascades. Relationship UUIDs are primary keys and survive profile deletion. Version-aware passage fingerprints and profile fingerprints are represented. Status fields are independent; `NO_EVIDENCE` is supported and `NOT_APPLICABLE` is rejected.

The approved SQL integrity rules include composite endpoint/profile foreign keys, deferred evidence-role ownership checks, one current profile per document, one active generation run, no self-relationship, multiple relationships per pair, and `UNIQUE (relationship_id, revision)` for curation history. Run recovery after interruption remains backend work.

Normal regeneration retains historical profiles. On explicit profile deletion, passage-linked evidence is deleted. A deferred delete trigger reassesses affected relationships at transaction completion: it sets `UNVERIFIED` if any evidence link remains and `NO_EVIDENCE` if none remains. Relationship UUID, curation status and curation history remain. Document deletion still cascades incident relationships and their history.

## Static review

**Static status: PASS.** No SQL was parsed or executed by PostgreSQL, so runtime validation is intentionally pending.

- DDL uses `BEGIN`/`COMMIT`, `lock_timeout = '5s'`, and `statement_timeout = '60s'`.
- Target features are compatible by static review with PostgreSQL 17.11, including partial expression indexes, column-list `ON DELETE SET NULL`, JSONB, and deferred constraint triggers. `gen_random_uuid()` is available on PostgreSQL 17 without extension changes.
- The migration adds only the six tables, their indexes/constraints, and two schema-local trigger functions. It changes no existing table, extension, role, grant or configuration.
- Index coverage matches the approved map. The unique curation history index also covers `(relationship_id, revision)` lookups.
- The down migration takes `ACCESS EXCLUSIVE` locks before checking row counts, closing the concurrent-insert gap. It then drops in reverse dependency order. Unexpected external dependencies cause failure rather than cascade deletion.
- Synthetic cases are prepared for all approved statuses, one-active-run enforcement, one-current-profile enforcement, multiple relationships, self-edge rejection, ownership and deferred evidence checks, history revision uniqueness, profile deletion/status reassessment, relationship/curation preservation, document rename/delete cascades, subtransaction failure, and rollback/reapplication.
- SQL-enforced behavior is distinguished from backend work in the decision memo. Backend work still includes JSON/profile validation, content hash calculation, offset interpretation, regeneration matching, interrupted-run recovery, optimistic revision update logic, LLM lifecycle and permissions integration.

## Permissions plan

The plan is prepared but no privileges were changed. `postgres` is the temporary restore/migration operator and owns objects it creates in the rehearsal. `rag_local_app` is a runtime role with `USAGE` on `rag_local` and only `SELECT`, `INSERT`, `UPDATE`, `DELETE` on the six new tables when runtime integration is separately authorized. It receives no database/schema creation, DDL, ownership, `TRUNCATE`, `REFERENCES`, or `TRIGGER` rights; no sequence privilege is needed. No role attributes, grants, default privileges or ownership are changed in these artifacts. The full plan and runtime permission caveat are in the decision memo.

## Baseline and backup

Task A remains recorded in [PHASE_18_4_3_4A_BASELINE.md](</C:/Projects/rag-local/PHASE_18_4_3_4A_BASELINE.md>): remote PostgreSQL 17.11, client 17.12, 8 existing schema tables, 133 documents, 2,351 chunks with 768-dimensional embeddings, 132 original BYTEA files and 132/132 matching original-file SHA256 results.

Task B was performed manually by the user and was not repeated. Accepted custom backup: `\\192.168.70.128\RAGBackup\vectordb_phase184_20261230.dump`, 294,935,999 bytes, 92 archive TOC entries. The user-provided archive checks found all eight existing `rag_local` table definitions/data and archive readability. During this checkpoint I recalculated the file SHA256 without modifying it; it matches the expected value:

`5A0415D3835763D57D58A8AD1206C28639D69EA3A4C3F4483BD3808E039709B6`

The user accepted these backup security exceptions: SMB encryption and storage encryption verification are deferred; share and NTFS permissions have not been fully verified. Full restore verification remains deferred to 4B. It was not performed because the gate did not pass.

## Internal GO/NO-GO checks

| Check | Result | Evidence |
|---|---|---|
| Approved A–F decisions incorporated | PASS | Updated DDL, tests, decision memo and permissions plan |
| Final static review | PASS | No syntax/runtime execution; review findings above |
| Material design blocker | PASS | No unresolved material schema decision blocks a rehearsal; remaining application semantics are listed as non-blocking to schema rehearsal |
| Backup checksum | PASS | Recalculated SHA256 matches the supplied expected hash |
| Temporary database target | PASS | Read-only catalog query on explicit `192.168.70.128:5432/vectordb` found zero rows for `rag_local_phase1843_test_20261230` |
| Available PostgreSQL server data-volume space | **BLOCKED** | Local C: had 164,070,019,072 bytes free and mapped backup share R: had 72,501,977,088 bytes free, but neither verifies the PostgreSQL server's data volume. Remote WinRM by IP could not authenticate; WMI returned RPC unavailable. The application role cannot read `data_directory`. |
| Production isolation | PASS | Preflight query connected explicitly to `192.168.70.128:5432/vectordb` with read-only transaction; test script allows only exact temporary database plus explicit test GUC and refuses `vectordb`; no DDL/DML was run |
| Secure `postgres` authentication for database creation | **BLOCKED** | `psql -w` to explicit `vectordb` as `postgres` succeeded for read-only server metadata. A subsequent read-only preflight connection to database `postgres` failed with `FATAL: no pg_hba.conf entry for host "192.168.70.1", user "postgres", database "postgres", no encryption`. Per instruction, no retry or authentication change was attempted. |

## Stop point and next requirement

Per the internal checkpoint, **do not create the temporary database and do not run restore, up, verify, test or down scripts** until both blockers are resolved:

1. Verify free capacity on the PostgreSQL server volume that will hold the temporary database. Provide that result from the server console/authorized management path; local C: and the RAGBackup share are not substitutes.
2. Resolve the PostgreSQL host authentication rule for the `postgres` database/connection (the recorded `pg_hba.conf` failure says `no encryption`) through the authorized server administration path. Per instruction, no credentials are requested in chat and no further authentication attempt is made here.

Once these are verified, the already-absent exact temporary database target can be used for the authorized B1–B4 rehearsal. No database changes were performed during this session.
