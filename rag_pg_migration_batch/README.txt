LOCAL RAG - PostgreSQL/pgvector + conversation persistence batch

TARGET PROJECT
  C:\Projects\rag-local

IMPORTANT
  - This batch does not delete or modify the old ChromaDB directory.
  - It switches the app's vector storage to PostgreSQL schema rag_local.
  - The schema is separate from the rest of vectordb.
  - PostgreSQL already has pgvector 0.8.7 and the embedding dimension was confirmed as 768.
  - Before applying, stop the FastAPI backend (Ctrl+C). The Vite frontend may stay running.

1) PostgreSQL role
  Open pgAdmin Query Tool for vectordb as a PostgreSQL administrator.
  Edit sql/00_create_app_role.sql and replace BOTH occurrences of
  REPLACE_WITH_STRONG_PASSWORD with your own strong password. Execute it.
  This creates/updates role rag_local_app and grants CONNECT and CREATE on vectordb.

2) Apply code batch
  Extract this ZIP. Open PowerShell in the extracted folder and run:
      .\apply_batch.ps1
  The script creates a timestamped backup folder inside C:\Projects\rag-local
  and copies the changed files.

3) Install PostgreSQL driver
  In the project's activated virtual environment:
      cd C:\Projects\rag-local
      .\.venv\Scripts\Activate.ps1
      pip install "psycopg[binary]"

4) Configure .env
  The patch script appends PG settings if they do not already exist.
  Edit C:\Projects\rag-local\.env and set PG_PASSWORD to the password used in step 1.
  Keep the existing Ollama settings in the file.

  PG_HOST=192.168.70.128
  PG_PORT=5432
  PG_DATABASE=vectordb
  PG_USER=rag_local_app
  PG_PASSWORD=your-password
  PG_SCHEMA=rag_local

5) Start backend
  From C:\Projects\rag-local with the virtual environment activated:
      python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
  On first startup the app creates schema rag_local and its tables/indexes.

6) Start/check frontend
  In a second PowerShell window:
      cd C:\Projects\rag-local\frontend
      npm run dev
  Open http://localhost:5173

7) Migration validation
  - Check API /health; the chunk count should initially be 0 in PostgreSQL.
  - Upload one PDF through the UI; verify its chunks show in Documents.
  - Ask a question and verify answer/sources.
  - Verify conversation appears in history; rename, reopen, and delete test chat.
  - Close/restart backend and browser; verify chat history remains.
  - Only after validation, upload/re-ingest the remaining PDFs.

ROLLBACK
  Stop the backend and restore changed source files from the timestamped backup folder.
  ChromaDB data was not deleted; it remains at the original chroma_db path.

NOTES
  This batch intentionally does not automatically import ChromaDB data. Re-ingestion
  generates fresh embeddings with the current embedding model and stores chunks in pgvector.
  Each PDF replacement is transactional: previous chunks remain if embedding or insertion fails.
