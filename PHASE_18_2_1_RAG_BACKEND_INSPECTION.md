# Phase 18.2.1 — RAG Local Backend Integration Point Inspection

**Scope:** source inspection only. No source, schema, configuration, database records, or frontend code were modified during this inspection.

## 1. Executive summary

The active backend is a compact FastAPI application with one router module, a RAG class, a PostgreSQL/pgvector access class, and a page-based ingestion pipeline. Database access is direct `psycopg` SQL; there are no SQLAlchemy ORM models or Alembic migrations in the active `app/` tree. Ollama chat and embedding requests use synchronous `requests` calls. The LLM call is plain text chat and does not request or validate structured JSON.

The best existing input for graph extraction is the indexed chunk store. `VectorStore.chunks_for_source_content(source)` returns all chunks for a single exact source with `chunk_id`, `text`, `source`, `page`, and `chunk_index`; `GET /documents/content?source=...` wraps that method. Graph extraction therefore need not upload or parse originals. Existing provenance is filename/source plus page/chunk coordinates. `chunk_id` is derived from source, page and per-page index, so it can change on rename and can identify different text after reprocessing at the same position.

There is no background job framework, authentication/authorization implementation, or separate API router package structure. The current routes are predominantly synchronous. PostgreSQL document/chunk/file relationships provide cascading deletion behavior, but no graph persistence exists. `ensure_schema()` is runtime DDL and also enforces a default General category (`category_id = 1`), so future schema work needs to preserve that invariant and account for Phase 15 `document_files` BYTEA storage.

## 2. Actual backend architecture

| Concern | Verified implementation |
|---|---|
| Process entry | `app/api/main.py` creates `FastAPI`, adds permissive CORS, includes `app.api.routes.router`, and defines `/`. `main.py` is a separate CLI for PDF ingestion and interactive QA. |
| Settings | `app/config.py` uses Pydantic Settings with `.env` and defaults including Ollama URL, model names, chunk size/overlap, temperature, and timeout. Secret values are intentionally omitted here. |
| Database | `app/db.py` exposes `connect()` using `psycopg.connect` and `ensure_schema()` with inline DDL. |
| RAG | `app/rag/qa.py:RAGQA` performs query routing/retrieval, prompt construction and Ollama answer generation. |
| Retrieval | `app/retrieval/vector_store.py:VectorStore` runs direct PostgreSQL SQL for vectors, lexical/exact search, listing, chunk reads, and deletion. |
| Ingestion | `app/ingestion/pipeline.py` handles PDF, DOCX, TXT and Markdown input, delegates page extraction to `pdf_loader.py`, chunks in `chunker.py`, embeds via `OllamaEmbeddings`, and indexes via `VectorStore`. |
| Frontend transport | `frontend/src/api.js` uses `fetch` against `VITE_API_BASE` (default local port 8000) and calls existing REST paths. |

## 3. Ollama integration analysis

### Verified implementation

- `app/config.py:Settings` exposes `ollama_base_url`, `llm_model`, `embedding_model`, `temperature`, and `ollama_timeout`. Defaults name `qwen3.5:4b` and `embeddinggemma-2:740m`; runtime values can be overridden through environment settings. No secrets are included here.
- `RAGQA.__init__` in `app/rag/qa.py` captures the configured base URL and LLM model. `_transform_previous_answer()` and `ask()` call `POST {base_url}/api/chat` with `requests.post`, `stream: false`, `think: false`, configured temperature, and `settings.ollama_timeout`. They call `raise_for_status()` and read `response.json()["message"]["content"]`.
- `OllamaEmbeddings` in `app/embeddings/ollama_embeddings.py` posts to `/api/embed`; it supports one string or batches (default batch size 32). Its timeout is hard-coded to 180 seconds rather than `settings.ollama_timeout`.
- Model selection is configuration-based for RAG and embeddings. The embedding class accepts an explicit constructor model; chat currently uses the configured model. API schemas do not expose model selection.
- Prompt construction is inline in `app/rag/qa.py`: `SYSTEM_PROMPT`, contextual transformation prompt, and the evidence prompt assembled in `ask()` from retrieved chunks. There is no reusable prompt-template abstraction.
- No `format` JSON schema or JSON mode is sent to Ollama. No parsed structured response validation is present. `requests.Response.json()` only parses the Ollama envelope; assistant content is returned as text. Structured KG output compatibility is **not demonstrated** by the existing implementation.
- Exceptions from HTTP/network/response parsing generally propagate from the service; `/ask` catches broadly and returns HTTP 500 after persisting an error answer. Embedding/ingestion errors propagate to callers, with upload route wrapping them as HTTP 500. No retry or cancellation policy is visible.

### Reuse recommendation

Reuse the configured Ollama URL and model settings, but put extraction behind a dedicated service that owns its extraction prompt, response schema validation, retries/error mapping, and per-request model/timeout policy. Test the exact installed Ollama/model behavior for JSON or schema-constrained output before relying on it. Keep this service synchronous initially if called from a synchronous route, or move blocking HTTP and DB work to an explicitly chosen worker/async boundary; do not call blocking `requests` directly from an `async def` route.

## 4. Document and chunk architecture

### Ingestion flow

1. `POST /documents/upload` in `app/api/routes.py` reads bytes from FastAPI `UploadFile`, validates supported suffix and some file structure, and calls the relevant bytes-based ingestion function.
2. `ingest_pdf_bytes`, `ingest_docx_bytes`, or `ingest_text_bytes` in `app/ingestion/pipeline.py` extracts text. DOCX is temporarily converted with LibreOffice to PDF, retaining original DOCX source naming; TXT/MD is decoded directly and assigned page `0`.
3. `load_pdf()` in `app/ingestion/pdf_loader.py` extracts text by page. PyMuPDF is primary, with PDFium fallback for selected suspect Chinese-font cases.
4. `_index_pages()` calls `create_chunks()` with configured `chunk_size` (default 1000 characters) and `chunk_overlap` (default 200 characters), embeds chunk text, and calls `VectorStore.add_chunks()`.
5. The DB document key is `documents.source` (filename string). `document_chunks.chunk_id` is a 16-character SHA-256 prefix of `source|page|index`; `chunk_index` starts at 1 per page. Chunk rows store `content`, not a separate metadata JSON field.

### Existing access and lifecycle

- `VectorStore.chunks_for_source_content(source)` selects all source chunks ordered by page and chunk index. It returns `chunk_id`, `text` (mapped from `content`), `source`, `page`, `chunk_index`, plus synthetic retrieval score fields.
- `GET /documents/content` in `app/api/routes.py` verifies exact document existence, calls the above method, checks returned source equality, and returns `{source, document_exists, chunk_count, chunks}`. `frontend/src/api.js:documentContent` already calls it.
- Re-indexing in `VectorStore.add_chunks()` upserts the document row and deletes all old chunks for that source before inserting the new set in a transaction. Existing `category_id` is not overwritten by this upsert.
- `DELETE /documents/{source}` calls `VectorStore.delete_document()`. The `documents.source` foreign keys cascade to chunks and stored files. No graph data currently exists, so future graph cleanup behavior needs explicit design.
- `PATCH /documents/{source}/rename` updates the document source in PostgreSQL with `ON UPDATE CASCADE` relationships; comments state chunk IDs, vectors, pages, file IDs, BYTEA, hashes and sizes are retained. It also updates source-like keys in historical `messages.sources` JSONB. Filename-derived chunk IDs are not recalculated by this rename path.

### Original files and category

`document_files` stores `file_data BYTEA`, metadata (`filename`, `file_extension`, `mime_type`, `file_size`, `sha256`) and `file_role` (`original` or `view_pdf`). PDF/DOCX/TXT originals and DOCX view PDFs are stored there by the upload route; Markdown remains filesystem-backed. `documents.category_id` is `BIGINT NOT NULL DEFAULT 1`, references `document_categories.id`, and deletion of a referenced category is restricted. Category ID 1 is explicitly checked/ensured as General by `ensure_schema()`.

## 5. Citation and provenance analysis

- Durable document identifier: `documents.source`, currently the exact original filename. It is also the primary key and is referenced by chunk `source` and `document_files.document_source`.
- Durable chunk locator: `document_chunks.chunk_id`; supporting ordering/location fields are `page` and `chunk_index`. Text files use page `0` as the non-paginated sentinel.
- There is no independent document UUID, immutable original filename field, byte offset, character span, or extraction-version field in the inspected schema.
- `RAGQA._sources_from_citations()` deduplicates retrieved items by `(source, page, chunk_index)` and returns source entries with `source`, positive `page` when available, and `chunk_index`. It does not include `chunk_id` in this citation projection.
- `/ask` returns `sources` and `retrieved_chunks`; assistant conversation history persists `sources` as JSONB in `messages.sources`. Frontend chat components render source references; `frontend/src/components/chat/SourceReferences.jsx` is the relevant renderer. `frontend/src/api.js:ask` transports the payload.
- Graph provenance can reuse `source`, `chunk_id`, `page`, and `chunk_index`, ideally storing the exact source chunk ID and optional extracted quote/text span with each assertion. `source` is mutable on rename and `chunk_id` is positional; these limitations should be addressed if long-lived auditability is required. Source offsets or immutable document IDs do not exist in the inspected implementation.

## 6. PostgreSQL architecture

### Connection and schema

- `app/db.py:connect()` creates a fresh synchronous psycopg connection per call with a 5-second connection timeout. There is no connection pool or ORM session layer in active application code.
- Schema is selected through `settings.pg_schema` (default `rag_local`). SQL generally qualifies tables with the configured schema. `ensure_schema()` creates tables/indexes and commits; it is called by `VectorStore.__init__` and some routes such as conversation operations. Initialization is therefore runtime DDL, not solely an offline migration step.
- No SQLAlchemy, Alembic, or migration framework usage was found in the active app. Root SQL files include historical/phase scripts, while primary runtime definitions are in `app/db.py`; the repo also contains a separate migration batch/patch snapshot that should not be confused with active `app/` code.

### Active tables in `ensure_schema()`

| Table | Key fields / relationship |
|---|---|
| `document_categories` | `id BIGINT` PK, unique `name`, description, created timestamp. |
| `documents` | `source TEXT` PK; `category_id BIGINT NOT NULL DEFAULT 1` FK to categories with `ON DELETE RESTRICT`; created/updated timestamps. |
| `document_chunks` | `chunk_id TEXT` PK; `source` FK to documents with `ON UPDATE CASCADE ON DELETE CASCADE`; `page`, `chunk_index`, `content`, `embedding VECTOR(768)`; HNSW cosine index. |
| `document_files` | UUID `file_id`; `document_source` FK to documents with update/delete cascade; `file_role`; filename/type/data/size/hash/timestamps; unique `(document_source,file_role)`. |
| `conversations` | UUID id, title and timestamps. |
| `messages` | UUID id; conversation FK cascade delete; role/content; `sources JSONB`; created timestamp; conversation/time index. |

Routes also use `favorites` and `document_search_history`; these are referenced by active SQL and represented in `phase_16_5_3_1_favorites_search_history.sql`, rather than created in the shown `ensure_schema()` body. This is a convention inconsistency: runtime `ensure_schema()` does not define every table used by routes.

### Transactions and Phase 15 implications

Most helpers use `with connect() as conn` and explicit `conn.commit()` for multi-statement operations; psycopg connection context also handles transaction/connection cleanup. Some operations (including `store_document_file` and `delete_document_file`) rely on connection context completion without an explicit `commit()` statement. Upload orchestration spans multiple independent transactions across indexing and BYTEA storage, with compensating restoration code; it is not one atomic DB transaction across all phases.

The Phase 15 BYTEA design means original binaries can be retrieved through `get_document_file()` and are not needed for KG extraction if indexed chunks suffice. Reuse text from `document_chunks` to avoid another parser path. Any future schema design must preserve the `category_id` default/FK, document-source cascades, and file storage behavior. This inspection did not connect to PostgreSQL or inspect live catalogs/data.

## 7. FastAPI architecture

- There is a single `APIRouter` in `app/api/routes.py`, included once from `app/api/main.py`; routes are not split into feature routers.
- Request models are in `app/api/schemas.py` (Pydantic), including `AskRequest`, retrieval models, category/document models and conversation models. Responses are mostly plain dictionaries/lists without declared response models.
- `app/api/dependencies.py` uses `@lru_cache` providers for `RAGQA`, `VectorStore`, and `OllamaEmbeddings`; route functions use `Depends` for these objects. Other routes call `connect()` or helpers directly.
- No authentication or authorization middleware/dependencies were found. CORS allows all origins, methods and headers with credentials in `app/api/main.py`.
- `POST /documents/upload` is `async def` because it reads an `UploadFile`; the ingestion and DB calls it invokes are synchronous. Most other endpoint functions are synchronous.
- No FastAPI `BackgroundTasks`, task queue, persistent job table, or worker implementation was found. `/health`, upload, document list/content/search/download/edit/delete, `/retrieve`, `/retrieve/unified`, `/search/exact`, `/ask`, conversations, categories, favorites and search history are implemented in `routes.py`.
- Error handling generally maps exceptions to `HTTPException`, often with broad 500 responses. Some endpoints expose exception text in details; a future extraction API should define safe, stable error responses and operational status.

### API placement recommendation

A future KG router can follow the existing Pydantic + `Depends` style but should be introduced as its own router module and service dependencies rather than expanding the already broad `routes.py`. Read-only graph query endpoints and extraction-job submission/status endpoints should have distinct schemas. Keep document-source validation aligned with exact filename semantics until an immutable document identifier is introduced.

## 8. Integration point classification

| Knowledge Graph Requirement | Existing RAG Local Component | Actual File/Function | Reuse Possibility | Missing Capability |
|---|---|---|---|---|
| Ollama integration | Settings + synchronous chat/embedding clients | `app/config.py:Settings`; `RAGQA.ask`; `OllamaEmbeddings.embed_text(s)` | Reuse URL/model configuration and HTTP conventions | No reusable chat client abstraction for extraction; no structured output validation, retry, or per-job model controls |
| Document text access | Indexed chunk content in PostgreSQL | `VectorStore.chunks_for_source_content(source)` | Directly reuse indexed text, no upload or parsing | No bulk all-documents chunk iterator/job checkpoint API; endpoint is per source |
| Chunk retrieval | Ordered page chunks | `document_chunks`; `VectorStore.chunks_for_source_content`; `GET /documents/content` | Strong fit for chunk-by-chunk extraction | No graph-specific chunk status/version tracking |
| Document provenance | Filename/source FK and chunk coordinates | `documents.source`; chunk `chunk_id`, `page`, `chunk_index` | Carry source + chunk locator into extraction assertions | No immutable document ID, text span, parser/model version, or source snapshot |
| Citation handling | API `sources` projection and JSONB conversation history | `RAGQA._sources_from_citations`; `/ask`; `messages.sources`; `SourceReferences.jsx` | Reuse source/page/chunk conventions and UI linking | Current citation projection omits `chunk_id`; graph evidence schema is absent |
| Database persistence | psycopg and configured schema | `app/db.py:connect/ensure_schema`; `VectorStore` | Follow parameterized SQL and transaction context style | No KG tables/repository/ORM/migration framework; runtime DDL inconsistency with SQL scripts |
| API services | FastAPI router + cached dependencies | `app/api/routes.py`; `app/api/dependencies.py`; schemas | Follow Pydantic, `Depends`, HTTPException conventions | No feature router separation, response schema discipline varies |
| Background processing | None found | Synchronous `routes.py` and ingestion pipeline | Reuse service functions from a future worker boundary | No queue, durable job state, progress, retry, cancellation, or worker process |
| Frontend communication | Fetch wrapper and REST methods | `frontend/src/api.js`, React pages/components | Add API methods and graph UI components | No graph endpoints/state, visualization library or job polling pattern identified |

## 9. Technical constraints and risks

### Verified facts

- Blocking `requests` and synchronous DB calls are used in the main processing paths. The upload endpoint is async but calls synchronous ingestion and storage work after reading the upload.
- Chat requests use plain text responses; no structured JSON mode/schema is requested or checked.
- Chunking is character-based (defaults 1000/200), page-separated, and only whitespace-boundary aware. It does not use model token counts.
- A document reingest deletes and replaces its existing chunk rows. The graph has no current lifecycle hook.
- Document deletion cascades to chunks and stored files. Rename cascades source FK values while preserving existing chunk IDs per code comments and SQL constraints.
- `chunk_id` is based on source/page/index, not content hash. Duplicate entity handling does not exist because graph entities do not exist yet.
- Transactions are local to helper calls; upload/index/file operations span multiple transactions and use compensating actions.
- No background worker/job system was found. Existing `ollama_timeout` default is 600 seconds; the embedding client separately uses 180 seconds.

### Implications and recommendations

- Keep extraction bounded by one chunk or small batches; log provenance and model/version; validate every model response before persistence.
- Define deterministic normalization and entity identity rules before deduplication. Store extraction evidence and confidence separately from canonical entities so duplicate resolution can be revised.
- Reprocessing should replace or version graph assertions for the affected source transactionally. Rename should preserve provenance references or update them via a stable document key. Deletion should explicitly cascade or mark graph evidence as removed.
- For long-running work, use a durable job record and worker/queue or another persistent execution strategy. FastAPI in-process background work alone would not provide restart recovery. Expose job status/progress and idempotent submission semantics.
- Avoid parallel extraction requests without a concurrency limit: configured Ollama service throughput and safe limits were not inspected. A shared request timeout does not guarantee cancellation of DB writes or job-level recovery.

## 10. Recommended Knowledge Graph integration boundaries

1. **Extraction service:** accepts an existing `source` and selected stored chunks; calls the configured Ollama endpoint; validates structured output and attaches `chunk_id`, page and source to each assertion. No document parsing responsibility.
2. **Entity normalization service:** deterministic normalization/type rules, alias matching and duplicate review policy, separated from LLM extraction so entity resolution is testable and repeatable.
3. **Relationship management service:** validates subject/predicate/object references, direction/type constraints, duplicate semantics and evidence aggregation. Preserve each supporting chunk citation even when relationships merge.
4. **Graph persistence layer:** isolated repository using `psycopg` and `settings.pg_schema`; define transaction/idempotency and lifecycle behavior for reingest, rename, category changes and delete. Preserve category and BYTEA architecture; do not overload `document_chunks` with graph records.
5. **Knowledge Graph API:** dedicated router and Pydantic request/response/job models, injected services, safe error mapping, and read/query endpoints separate from mutation/job controls.
6. **React visualization interface:** add a feature page/component and API methods in `frontend/src/api.js`; display source/page/chunk evidence on nodes/edges and support filters. No current graph visualization dependency or interface exists.

## 11. Recommended next implementation steps

1. Confirm supported Ollama structured-output behavior against the actual deployed Ollama version and `qwen3.5:4b` model; record response shape and failure cases before designing extraction persistence.
2. Specify graph entities, relationship types, evidence/provenance fields, deduplication rules, reprocessing semantics, and rename/delete behavior.
3. Choose stable identifiers. At minimum, carry `source + chunk_id + page + chunk_index`; decide whether to add an immutable document ID and content/version fingerprint in a separately reviewed schema phase.
4. Design persistence and migration ownership, including how current runtime `ensure_schema()` and standalone SQL scripts will be coordinated; retain `category_id` and Phase 15 `document_files` constraints.
5. Define synchronous versus worker execution, job state/progress, retry, concurrency limits, idempotency and cancellation/restart behavior.
6. Implement a chunk-backed extraction service and graph repository before exposing API mutations; add focused validation and observability.
7. Add dedicated API endpoints and frontend graph browsing only after storage/provenance contracts are fixed.

## 12. Verification limitations

- This report is based on source/configuration inspection; no PostgreSQL connection, live schema/catalog query, Ollama request, API request, browser interaction, or test suite was run.
- `.env` was not printed or included in this report. Runtime overrides and actual deployed values are not confirmed.
- Repository contains backups, migration snapshots and alternate frontend trees. Findings above refer to active `app/` and `frontend/` paths unless explicitly noted; the running process version was not verified.
- Existing code paths and comments establish intended behavior, not operational correctness. In particular, live table availability for `favorites` and `document_search_history`, exact Ollama/model JSON support, runtime concurrency, and DB version/extensions remain unverified.
