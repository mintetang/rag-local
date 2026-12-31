# Phase 18.4.4.3 — Document Intelligence Implementation Report

Date: 2026-12-30  
Status: implementation and local mocked tests complete; isolated database and real-model validation prepared but not executed.

## Scope and baseline

This batch adds an opt-in, single-document profiling path using existing document storage, indexed chunks, the configured local Ollama endpoint, and the existing Knowledge Map tables. `KNOWLEDGE_MAP_ENABLED` remains false by default. No schema or production configuration changes, SQL execution, database writes, POC import, real LLM calls, embedding calls, lifecycle hooks, public API, frontend, Hermes, retrieval algorithm, or V7 prototype changes were made.

The implementation preserves the accepted Phase 15, Phase 16, Phase 18.3 V7, Phase 18.4.3, and Phase 18.4.4.2 baselines. It does not implement relationship discovery or evidence validation, multi-document/full-run orchestration, or automatic document lifecycle hooks.

## Architecture and files

- `app/knowledge_map/source.py` reads original file records and indexed chunks, validates their consistency, and builds a complete-document fingerprint.
- `app/knowledge_map/passages.py` selects pages, segments indexed text, creates deterministic references and offsets, and applies a bounded beginning/end token-budget policy.
- `app/knowledge_map/intelligence.py` formats the versioned untrusted-content prompt, calls the configured local Ollama model with thinking disabled, and validates response shape and evidence references. It permits at most two attempts and one concurrent Knowledge Map request.
- `app/knowledge_map/service.py` checks reuse, profiles outside write transactions, rechecks source fingerprints, and atomically publishes a profile and its passages while preserving historical profiles.
- `app/knowledge_map/manual_validate.py` is a manually invoked runner hard-guarded to the approved temporary database, VM address, and `rag_local_app` role. It lists sources and records sanitized validation metrics.
- `tests/test_knowledge_map_document_intelligence.py` contains deterministic mocked tests for selection, fingerprinting, passage construction, source consistency, output validation, generation limits, coverage, reuse, concurrency, and rollback behavior.
- `tests/test_knowledge_map_profile_postgres_integration.py` is an opt-in, rollback-only integration test. It was prepared but not run.
- `app/config.py` adds the default-off feature flag and configurable profile, extraction, passage, and token-policy versions/budgets.

The existing repository methods are used through caller-managed connection contexts. Repository methods do not commit or roll back. The new service uses existing tables only.

## Fingerprints, passages, and selection

For PostgreSQL-stored originals, the source fingerprint reuses the stored SHA256 after recalculating and verifying it against the BYTEA. Markdown files use SHA256 of the configured filesystem original. The extraction fingerprint is SHA256 of canonical UTF-8 JSON containing the extraction version and all indexed page numbers/text in numeric page order. It excludes source filename, category, timestamps, and chunk IDs. All indexed pages participate even when bounded profiling omits pages.

Chunks are read in page/chunk-index order. Overlapping chunk text is stitched by removing the longest matching suffix/prefix overlap (bounded at 4,096 characters). Missing, empty, out-of-order, duplicate-index, invalid-page, or original/index text disagreement prevents publication.

Passages use exact indexed text, SHA256 of that UTF-8 text, and half-open Unicode code-point offsets. References use `km-passage-ref-v1:p{page}:cp:{start}-{end}` for physical pages and `km-passage-ref-v1:u0:cp:{start}-{end}` when a reliable physical page does not exist. Page zero is never persisted as a physical page number. Chunk locators are optional, mutable hints; they are revalidated and refreshed on compatible profile reuse.

The default page limit is 20. At or below the limit, all available indexed pages are selected. Above it, selection is approximately 75% from the beginning and 25% from the end, with deterministic rounding (the default 20 selects the first 15 and last 5). Missing physical pages are reported. Non-paginated material is represented as one logical stream and uses a deterministic 3:1 beginning/end passage priority when the prompt budget requires omission.

The configured initial budget is 8,192 estimated input tokens plus 2,048 reserved output tokens; passage maximum is 1,200 Unicode characters. The deterministic estimate is `ceil(UTF-8 bytes / 3)`, applied to the complete system and user prompt, including references and instructions. This is a guardrail estimate, not a tokenizer-exact count. The model receives `num_ctx=10240`, `num_predict=2048`, JSON response format, and `think=false`.

## Profile structure and coverage

The generated profile JSON contains:

- `main_objective`: nonempty statement and one or more supplied evidence references.
- `summary`: nonempty statement and one or more supplied evidence references.
- `key_points`: 1–40 entries with stable profile-local IDs, statements, and supplied evidence references.
- `keywords`: 1–30 nonempty strings that occur in supplied text.
- `profile_schema_version`, `extraction_version`, `coverage`, and `generation_metadata`.

The validator rejects malformed fields, unknown references, empty evidence lists, keywords absent from supplied passages, and claims with no lexical support in their cited evidence. Lexical support is a conservative heuristic, not semantic entailment verification; human/model quality review remains necessary.

Coverage metadata records `FULL` or `PARTIAL`, coverage unit, total physical pages where available, available indexed page count, initially selected and actually supplied/analyzed pages, page ranges, page limit and strategy, indexed/analyzed character totals, percentage, token limits and estimate, omitted references and limitation reasons, prompt/policy versions, and a backend-generated notification. `FULL` requires all indexed characters and all known physical pages to be represented with no token omissions. A missing physical page count or missing indexed physical page prevents a false `FULL` classification. PARTIAL profiles may be stored as Ready when the generated output and evidence validate.

Example generated notification:

> Only 20 of 82 pages were analyzed (pages 1-15 and 78-82) to improve generation performance. Some topics and relationships may not have been identified.

Notifications are stored as backend metadata. Frontend presentation remains Phase 18.4.5.

## Reuse, transactions, and concurrency

Reuse requires a Ready current profile, matching original and full extraction fingerprints, extraction version, profile schema version, profiling policy, page/passage/token settings, prompt version, and intact stored passages/evidence references. Changed unselected indexed content therefore invalidates reuse. Rename and category changes do not change the relevant content fingerprints. Compatible reuse performs a short locked recheck and refreshes only non-authoritative chunk locators.

Generation runs before the write transaction. Publication then locks the document row, original-file rows, and current chunk rows, rereads and compares both fingerprints, and rejects a stale generated result. The existing reindex flow first updates the document row, so publication and that flow serialize on the document lock. Profile supersession, new profile insertion, and passage insertion share one connection transaction; an exception escapes the context and rolls back the entire publication. Concurrent generation is serialized at publication and a compatible already-published current profile can be reused. Historical profiles and their passage records are retained.

The Windows Markdown persistence guard holds a read-only file handle denying write/delete sharing during the publication check and transaction. This code path was syntax-checked but not exercised on the Windows host in this batch. The database integration test is intended to verify actual locking and transaction behavior.

## Test results

Executed locally with the project virtual environment:

- `.venv\Scripts\python.exe -m pytest tests -q` — **98 passed, 2 skipped, 55 subtests passed**. The skipped tests are opt-in PostgreSQL integration tests.
- `.venv\Scripts\python.exe -m pytest tests\test_knowledge_map_document_intelligence.py tests\test_knowledge_map_foundation.py -q` — **35 passed, 6 subtests passed**.
- `py_compile` on all new Knowledge Map modules, the manual runner, and both Knowledge Map unit/integration test modules — **passed**.

No PostgreSQL command, SQL migration, integration test, database write, Ollama request, or embedding request was executed. The successful results are local mocked/unit and regression tests only.

## Prepared isolated PostgreSQL integration test

`tests/test_knowledge_map_profile_postgres_integration.py` requires `KNOWLEDGE_MAP_PROFILE_POSTGRES_INTEGRATION=1`, exact database name `rag_local_phase1843_test_20261230`, application role `rag_local_app`, and server address `192.168.70.128`. It verifies connection identity before any writes; mocks the profiler; checks profile creation, reuse without another model call, historical profile preservation, one current profile, coverage metadata, and rollback visibility from a second connection; and verifies synthetic rows are absent after rollback. It does not modify existing documents or commit synthetic rows.

Prepared one-line PowerShell command (run only during the separately authorized integration rehearsal; authentication must already be securely configured):

```powershell
$env:KNOWLEDGE_MAP_ENABLED='true'; $env:KNOWLEDGE_MAP_PROFILE_POSTGRES_INTEGRATION='1'; $env:PG_HOST='192.168.70.128'; $env:PG_PORT='5432'; $env:PG_DATABASE='rag_local_phase1843_test_20261230'; $env:PG_USER='rag_local_app'; $env:PG_SCHEMA='rag_local'; $env:KNOWLEDGE_MAP_TEST_DOCUMENT_SOURCE='REPLACE_WITH_A_VERIFIED_TEMP_DATABASE_SOURCE'; .venv\Scripts\python.exe -m pytest tests\test_knowledge_map_profile_postgres_integration.py -q
```

The placeholder must be replaced with an exact filename obtained from the isolated temporary database. No password is included in the command.

## Prepared local model validation

The runner first supports a read-only source listing. It requires the same isolated host/database/application-role target. After reviewing the exact available filenames, the prepared command below profiles the named PDFs and a selected Traditional Chinese file, then checks reuse. `Minitab Intro.pdf` is optional and only included if the source listing confirms it exists. `--force` intentionally requests a fresh profile in the temporary database; do not run this against production.

```powershell
$env:KNOWLEDGE_MAP_ENABLED='true'; $env:PG_HOST='192.168.70.128'; $env:PG_PORT='5432'; $env:PG_DATABASE='rag_local_phase1843_test_20261230'; $env:PG_USER='rag_local_app'; $env:PG_SCHEMA='rag_local'; .venv\Scripts\python.exe -m app.knowledge_map.manual_validate --list-sources; .venv\Scripts\python.exe -m app.knowledge_map.manual_validate --source 'Green Warehouse KPIs.pdf' --source 'FlexSim_vs_SIMUL8.pdf' --source 'REPLACE_WITH_VERIFIED_TRADITIONAL_CHINESE_FILENAME' --optional-source 'Minitab Intro.pdf' --force
```

The runner reports selected/analyzed pages, estimated input/output tokens, generation and processing time, reuse time, call/retry counts, coverage status, and notification. It does not print passage text or profile contents. The model validation command was prepared, not executed.

## Limitations and approvals

- The byte-based token estimator can differ from Qwen tokenizer counts; validate actual request/output behavior on the temporary database.
- Lexical grounding checks do not prove semantic entailment. Review real-model output and evidence quality before downstream use.
- PDF/DOCX page counts depend on successfully opening the original/companion PDF with PyMuPDF. Unknown counts are explicitly represented as a limitation.
- The Windows Markdown file-sharing guard and actual database lock behavior need isolated rehearsal.
- No schema changes or relationship discovery/evidence validation are included.
- There are no material unresolved design decisions blocking a temporary rehearsal. Actual PostgreSQL behavior, real local-model quality/performance, and formal milestone acceptance remain outstanding gates.

## Recommendation

**Implementation status: PASS. Phase 18.4.4.4 recommendation: NO-GO pending isolated PostgreSQL integration, actual local LLM validation, and formal acceptance of this milestone.** Do not enable Knowledge Map in production or proceed to Phase 18.4.4.4 based on mocked tests alone.
