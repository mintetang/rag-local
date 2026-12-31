# Phase 18.4.3.4A — Baseline and Preparation Status

Execution date: 2026-12-30 (Asia/Taipei)

## Scope and connection

Read-only baseline captured from the explicitly specified remote endpoint `192.168.70.128:5432`, database `vectordb`, schema `rag_local`. The session reported PostgreSQL server 17.11 (`x86_64-windows`, 64-bit), database `vectordb`, and application identity `rag_local_app`; `current_schema()` was `public` because the session search path did not select `rag_local`. Queries used fully qualified schema names and `default_transaction_read_only=on`. The installed client reports `pg_dump (PostgreSQL) 17.12` from `C:\Program Files\PostgreSQL\17\bin`.

No document contents, search query text, message contents, source paths or file names are included in this report.

## Existing schema

Eight ordinary tables were found; no `rag_local.km_%` tables exist.

| Table | Columns | Rows / size |
|---|---|---:|
| `conversations` | `id uuid`, `title text`, `created_at timestamptz`, `updated_at timestamptz` | 19 / 64 KiB |
| `document_categories` | `id bigint`, `name text`, `description text`, `created_at timestamptz` | 4 / 48 KiB |
| `document_chunks` | `chunk_id text`, `source text`, `page integer`, `chunk_index integer`, `content text`, `embedding vector` | 2,351 / 22 MiB |
| `document_files` | `file_id uuid`, `document_source text`, `file_role text`, `filename text`, `file_extension text`, `mime_type text`, `file_data bytea`, `file_size bigint`, `sha256 text`, `created_at timestamptz`, `updated_at timestamptz` | 152 / 244 MiB |
| `document_search_history` | `id bigint`, `query text`, `category_filter text`, `file_type_filter text`, `sort_option text`, `created_at timestamptz` | 15 / 48 KiB |
| `documents` | `source text`, `created_at timestamptz`, `updated_at timestamptz`, `category_id bigint` | 133 / 88 KiB |
| `favorites` | `id uuid`, `document_source text nullable`, `conversation_id uuid nullable`, `created_at timestamptz` | 2 / 80 KiB |
| `messages` | `id uuid`, `conversation_id uuid`, `role text`, `content text`, `sources jsonb`, `created_at timestamptz` | 202 / 464 KiB |

The largest listed relation is `document_files` at 244 MiB. Database total size is 323,204,787 bytes (about 308 MiB). Table sizes above include table indexes and TOAST.

### Constraints and indexes

- `conversations`: primary key `conversations_pkey (id)`.
- `document_categories`: primary key `(id)` and unique `name`.
- `documents`: primary key `(source)`; `category_id` references `document_categories(id)` with `ON DELETE RESTRICT`; index on `category_id`.
- `document_chunks`: primary key `(chunk_id)`; `source` references `documents(source)` with `ON UPDATE CASCADE ON DELETE CASCADE`; HNSW index `document_chunks_embedding_hnsw` using `vector_cosine_ops`.
- `document_files`: primary key `(file_id)`; `document_source` references `documents(source)` with `ON UPDATE CASCADE ON DELETE CASCADE`; unique `(document_source,file_role)`; checks restrict role to `original` or `view_pdf`, nonnegative size, and 64 hexadecimal SHA256 characters.
- `document_search_history`: primary key `(id)`; checks enforce nonempty query, category filter `all` or positive integer text, file types `all/pdf/docx/txt/md`, and sort choices `relevance/name/updated/created`; descending `(created_at,id)` index.
- `favorites`: primary key `(id)`; document source references `documents(source)` with update/delete cascade; conversation id references `conversations(id)` with delete cascade; check requires exactly one target; partial unique indexes enforce one favorite per non-null target; descending `(created_at,id)` index.
- `messages`: primary key `(id)`; conversation id references `conversations(id)` with delete cascade; role check allows `user/assistant/system`; index on `(conversation_id,created_at)`.

Installed extensions: `vector` 0.8.7, `pgcrypto` 1.3, `pg_trgm` 1.6, and `plpgsql` 1.0.

## Content and integrity aggregates

- Documents: 133.
- Chunks: 2,351.
- Non-null embeddings: 2,351; minimum and maximum dimension: 768.
- `document_files`: 132 original records and 20 `view_pdf` companion records (152 total). These counts are database records, not filesystem scans.
- Original-file SHA256 check: 132 checked, 132 match the stored SHA256, 0 mismatches. The check hashed each original BYTEA in memory and emitted only aggregate results.
- Categories: 4; favorites: 2; search history: 15; conversations: 19; messages: 202.

## Storage and citation dependencies

Application inspection found document originals and DOCX page-view PDF companions stored in `rag_local.document_files` as BYTEA, keyed by `document_source` and role. Its foreign key cascades document source renames and deletion. Retrieval chunks refer to the same document key through `document_chunks.source` and use the source for retrieval/citation provenance. Existing document/chunk/file rename and serving paths are in `app/api/routes.py`, `app/file_storage.py`, and `app/db.py`. The proposed migration must retain these keys and behaviors and must not alter existing tables.

## Backup and migration preparation blockers

- Free space observed: C: 164,239,433,728 bytes; G: 9,447,247,872 bytes. The database is about 308 MiB; free space alone does not establish backup security.
- The project directory is not a suitable confirmed confidential backup location: its ACL includes broad `Authenticated Users` modify access and `Users` read/execute access. Existing `backups` and `_backups` directories are inside this project tree.
- G: is identified by Windows as Google Drive and is cloud-synchronized, so it is excluded by the task instructions.
- No alternate protected backup directory was identified. No archive was created, and no password or credential was written to a command, report, log, or source file.
- The approved Phase 18.4.3.2 logical/physical design document is absent from this checkout. Search of tracked project files found no approved six-table specification. Therefore no migration SQL was authored: the table definitions, enum/check vocabularies, cardinalities, deletion behavior, indexes and required extension details must come from that authoritative design.
- Since no archive was created, there is no filename, timestamp, size, checksum, `pg_restore --list` result, or archive-content verification to report. Restore verification remains for Phase 18.4.3.4B.

## Status

Task A baseline captured. Task B is blocked pending a confirmed protected, non-cloud-synchronized destination (and appropriate backup authorization/authentication). Task C is blocked pending the approved Phase 18.4.3.2 specification. No database changes were made.
