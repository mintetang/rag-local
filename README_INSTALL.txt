RAG-local profiling-only patch

Files included:
- app/api/main.py
- app/api/routes.py
- app/rag/qa.py
- app/embeddings/ollama_embeddings.py
- app/retrieval/vector_store.py
- app/profiling.py (new helper)

app/config.py is unchanged.

Install (PowerShell, from C:\Projects\rag-local):
1. Stop Uvicorn.
2. Back up the five existing files, preserving their relative paths:
   $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
   $backup = ".\backup_profiling_$stamp"
   $files = @("app\api\main.py","app\api\routes.py","app\rag\qa.py","app\embeddings\ollama_embeddings.py","app\retrieval\vector_store.py")
   foreach ($file in $files) {
     $dest = Join-Path $backup $file
     New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
     Copy-Item $file $dest
   }
3. Extract this ZIP into C:\Projects\rag-local and overwrite the five existing files. The new app\profiling.py will be added.
4. Activate .venv and run: python -m compileall app
5. Start as usual: uvicorn app.api.main:app --reload

Benchmark:
- Run one warm-up POST /ask request.
- Run the same Siemens meeting-record question three times.
- Capture the Uvicorn console lines beginning `RAG_PROFILE`.
- Each line contains one JSON object with request_total_ms, stage timings, and metrics.
- Timings are milliseconds except Ollama native statistics, which are nanoseconds.
- Some timings are nested (for example route.rag_qa_call contains qa and component timings); do not sum nested stages.

Rollback:
- Stop Uvicorn.
- Restore the five backed-up files to their original locations.
- Delete app\profiling.py if it did not exist before the patch.

This is instrumentation only: it does not intentionally alter SQL, retrieval parameters, prompt text, model settings, or API response fields. It logs only POST /ask requests.
