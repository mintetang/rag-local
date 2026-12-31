# Phase 18.4.4.2 — Backend Inspection and Repository Foundation (Batch A)

Date: 2026-12-30

## Scope completed

This implementation adds the independent Knowledge Map feature flag, a transaction-aware PostgreSQL repository foundation, unit tests for the flag and caller-owned transaction behavior, and the approved KM-DEP-001 migration-package correction. It does not add lifecycle hooks, API routes, generation, regeneration matching, evidence validation, or curation behavior.

The pasted request available for this batch ends mid-sentence in Task A5 after “within the maintained migration”. This report covers the visible requirements and records that truncation as a scope limitation.

## Repository inspection

- Application entry point: `main.py` starts the ASGI application in `app.api.main`; FastAPI initialization and existing route inclusion are in `app/api/main.py` and `app/api/routes.py`.
- Module convention: feature code lives under `app/` with domain subpackages such as `app/rag`, `app/retrieval`, `app/ingestion`, and `app/embeddings`.
- Configuration: `app/config.py` uses `pydantic-settings` `BaseSettings`, reads the project `.env`, and exposes a module-level `settings` object. The new `KNOWLEDGE_MAP_ENABLED` setting is false by default; no live `.env` value was added.
- Database: `app/db.py` owns psycopg connection creation and currently passes configured host/database/user/password values from Settings. Existing services use psycopg connection contexts and qualified SQL. The Knowledge Map repository accepts a caller connection and does not duplicate connection setup.
- Existing lifecycle/indexing and storage: `app/api/routes.py`, `app/ingestion/pipeline.py`, `app/retrieval/vector_store.py`, and `app/file_storage.py`. File integrity uses SHA256 in `app/file_storage.py`; chunk records and citation source/page data are in the retrieval layer.
- Ollama: configuration is in Settings and embeddings in `app/embeddings/ollama_embeddings.py`; generation integration is intentionally untouched.
- Tests: the repository uses `unittest` tests collected by pytest. The added test file follows this convention.
- Schema source: `phase_18_4_3_4_up.sql`, `phase_18_4_3_4_verify.sql`, `phase_18_4_3_4_down.sql`, `PHASE_18_4_3_2_DATA_MODEL.md`, and the accepted Phase 18.4.3.4A baseline/report.

## Knowledge Map foundation

Added `app/knowledge_map/` with the package-level `is_enabled()` accessor and `KnowledgeMapRepository`. Repository operations cover current/by-UUID profiles, profile insert, passage retrieval and insert, relationship retrieval by UUID or document scope, evidence and curation history retrieval, and generation-run retrieval/insert/update.

All values use psycopg parameters. Schema/table names use `psycopg.sql.Identifier`. Repository methods require a caller-provided connection and contain no commit or rollback. The caller can compose related writes in one transaction using the existing connection infrastructure. No routes or lifecycle hooks were registered, so the flag does not alter existing RAG or Hermes MCP behavior.

Writes are persistence primitives only. Database constraints remain authoritative. No semantic generation, status transitions, regeneration matching, evidence validation, or curation rules were added.

## KM-DEP-001 migration correction

The maintained `phase_18_4_3_4_up.sql` now grants `SELECT`, `INSERT`, `UPDATE`, and `DELETE` to `rag_local_app` on exactly the six Knowledge Map tables. This is documented as revision KM-DEP-001; the accepted production correction was already applied manually and verified as 24 permissions.

`phase_18_4_3_4_verify.sql` now returns a 6 × 4 permission matrix. Acceptance is 24 rows with `granted = true` for every row. The down script was reviewed and left unchanged: dropping each table removes its table-level privileges with the object, and the script does not revoke grants from unrelated tables or roles. No migration SQL was executed against production or any database during this batch.

## Tests and static checks

Added tests for feature flag default, enabled, disabled, and repository write calls not committing or rolling back the caller connection. The focused test file passed: 5 passed. Python compilation checks passed for the changed application and test modules. The environment is not changed by these tests.

## Configuration

Set `KNOWLEDGE_MAP_ENABLED=true` in the intended process environment to enable the independent flag. It is disabled when unset. No production `.env` file was edited, and the application does not yet expose Knowledge Map routes or lifecycle behavior.

## Status and boundaries

Repository foundation and visible KM-DEP-001 requirements are implemented. Production behavior and schema remain unchanged. The user-provided request’s remainder after the truncated Task A5 sentence is unavailable, so any additional exact grant verification or report requirements that appeared after that point could not be applied.

## Batch A completion review

### Repository coverage and safety

The repository provides:

- Profiles: retrieve current by document source, retrieve by UUID, and insert.
- Passages: list by profile, retrieve by passage UUID or profile-scoped reference, and insert.
- Relationships: retrieve by permanent UUID and list across a selected document scope; rejected rows are excluded by default and can be explicitly included.
- Evidence and curation: retrieve relationship evidence joined to passage metadata and retrieve ordered curation history.
- Generation runs: retrieve by UUID, retrieve active run, insert, and update run status/statistics.

Focused mock tests verify UUIDs are passed as bound parameters, hostile-looking document names stay out of SQL text, profile-scoped passage references are bound, relationship document scopes are deduplicated and parameterized, rejected relationships are excluded by default, and run/profile/passage writes do not commit the caller's connection. Schema/table identifiers use psycopg `Identifier`; data values use placeholders. There are no connection-opening or transaction-finalization operations in the repository. No database-backed repository integration test exists yet.

### KM-DEP-001 migration review

The up migration remains transactional with 5-second lock and 60-second statement timeouts. Existing preflight protections remain: all eight baseline tables must exist; none of the six KM tables may exist; unexpected `km_` relations and preexisting trigger functions cause refusal. The migration does not alter existing table definitions. The rollback remains guarded by the six-table inventory, exclusive locks and emptiness checks; it uses plain reverse-order `DROP TABLE` statements without `CASCADE`.

Added preflight requires `current_user = postgres` and an existing `rag_local_app` role. After DDL, an ownership assertion requires all six KM tables to be owned by `postgres`; no `ALTER OWNER` is used. The runtime grant is limited to `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on exactly the six KM tables. The read-only verification script returns a 24-row privilege matrix and a six-row owner report. Based on the accepted permissions plan, expected ownership is `postgres`. The matrix and owner report were not executed in this review; prior accepted production verification recorded all 24 application CRUD permissions as passing, and actual temporary-database ownership still requires the isolated read-only verification command below.

The down migration is compatible with the expected owner: `postgres` is the migration/rollback operator. It does not revoke privileges from unrelated tables or roles. If executed by a different role, PostgreSQL ownership checks will fail safely and the transaction will roll back.

### Executed test results

- `pytest tests/test_knowledge_map_foundation.py -q`: **15 passed**.
- `pytest tests -q`: **76 passed, 2 failed, 49 subtests passed**. Both failures are in the pre-existing `tests/test_phase10_2_unified_retrieval.py` and arise because `app/rag/qa.py` calls `is_exact_search_query()` without importing it. The new test fake was updated to implement the already-used `list_documents()` dependency; this exposed the missing import. The QA implementation was left unchanged because this batch excludes core retrieval changes.
- `pytest tests -q --ignore=tests/test_phase10_2_unified_retrieval.py`: **70 passed, 49 subtests passed**.
- A pytest invocation at repository root was not usable: root-level `test_pdfium.py` executes on collection and treats pytest's `-q` argument as a PDF path, then exits. The backend suite was run by targeting `tests/`.
- Python compilation and `git diff --check` passed. Static SQL checks were added to the focused test file and passed. No SQL was sent to PostgreSQL, and no migration, verification SQL, or synthetic SQL was executed.

### Migration script SHA256

The values below were calculated after the final migration edits:

| Artifact | SHA256 |
|---|---|
| `phase_18_4_3_4_up.sql` | `7552773CBEBDAF2DCFCD67F6B7A3FF7F71ADEB3A6489FC3A85B7E28446798247` |
| `phase_18_4_3_4_verify.sql` | `A134DFD16E3C8FED5F2A52E4F4D8F284030D2AC0F870927387B079D336F2538E` |
| `phase_18_4_3_4_down.sql` | `6049429F3F4072C30AB5762746F5137B21AA17E3D4176631AE0C2451B84F0EA9` |

### Outstanding isolated database checks

These commands are proposals only. They target the previously approved temporary database, use `-w` for noninteractive authentication, and do not target production. Run them only in the separately authorized integration phase.

Read-only permission and ownership verification:

```powershell
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -w -X -h 192.168.70.128 -p 5432 -U postgres -d rag_local_phase1843_test_20261230 -v ON_ERROR_STOP=1 -f '.\phase_18_4_3_4_verify.sql'
```

Guarded synthetic integrity suite, which requires the approved temporary database name and rolls back its synthetic records:

```powershell
$env:PGOPTIONS='-c rag_local.synthetic_test_mode=approved_temp_restore'; & 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -w -X -h 192.168.70.128 -p 5432 -U postgres -d rag_local_phase1843_test_20261230 -v ON_ERROR_STOP=1 -f '.\phase_18_4_3_4_test.sql'; Remove-Item Env:PGOPTIONS
```

### Batch B recommendation at the original completion review

At that review point, the recommendation was **NO-GO pending the existing retrieval regression failure being resolved and isolated database verification being completed**. The KM-REG-001 test failure is resolved by the follow-up recorded below. Database integration SQL remains unexecuted under the phase restrictions.

## KM-REG-001 follow-up: resolved

The authoritative `is_exact_search_query()` definition is in `app/rag/query_router.py`. `app/rag/qa.py` already imports `classify_query` and `extract_exact_search_term` from that module, but its `retrieve()` method also calls `is_exact_search_query()` for automatic exact-versus-hybrid dispatch.

Git history confirms the issue predates Batch A. Commit `27d07f4` (2026-12-22, "fix context and following up questions in the Chat") changed the `qa.py` import from `extract_exact_search_term, is_exact_search_query` to `classify_query, extract_exact_search_term`, while leaving the existing `is_exact_search_query()` call in `retrieve()`. Batch A did not modify `app/rag/qa.py` before this follow-up.

Added `is_exact_search_query` to the existing import from `app.rag.query_router`. There is no circular import: `query_router.py` imports only `re` and `typing.Any` and does not import `qa.py`. No search algorithms, prompts, classifier rules, or citation code changed.

Actual test results after the correction:

- The two previously failing unified retrieval tests: **2 passed**.
- Complete backend suite, `pytest tests -q`: **78 passed, 49 subtests passed**.
- Knowledge Map foundation suite, `pytest tests/test_knowledge_map_foundation.py -q`: **15 passed**.

No database SQL, migration, production configuration, schema change, or Knowledge Map generation was performed. The only remaining limitation is that the isolated PostgreSQL permission/ownership and synthetic integrity checks remain pending; their proposed commands are listed above. The prior root-level pytest collection issue also remains if pytest is invoked without targeting `tests/`, because `test_pdfium.py` executes as a script during collection.

### Updated Batch B recommendation

**NO-GO pending isolated database verification.** KM-REG-001 is resolved and the requested Python suites are green. Proceeding beyond the repository foundation still requires the separately authorized temporary-database checks; this follow-up did not execute them.
