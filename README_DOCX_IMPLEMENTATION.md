# RAG-local DOCX ingestion patch

## Agreed behavior

- PDF ingestion, storage, citations, download and deletion remain page-based and unchanged in behavior.
- DOCX uploads are retained as original files under `data/docx/`.
- DOCX is converted to PDF by LibreOffice only in a temporary work directory for page-based extraction.
- Extracted DOCX chunks keep the original `.docx` filename as their source and the generated PDF page number as `page`.
- The temporary conversion PDF and isolated LibreOffice profile are removed automatically.
- DOCX downloads return the original `.docx`, never the conversion PDF.
- Markdown and TXT are not modified by this patch.
- No database migration, `vector_store.py` change, or `qa.py` citation change is required.

## Files in this patch

Copy these files over the matching files in `C:\Projects\rag-local`:

| Patch file | Destination |
|---|---|
| `app/config.py` | `app/config.py` |
| `app/api/routes.py` | `app/api/routes.py` |
| `app/ingestion/pipeline.py` | `app/ingestion/pipeline.py` |
| `app/ingestion/pdf_loader.py` | `app/ingestion/pdf_loader.py` |
| `frontend/src/App.jsx` | `frontend/src/App.jsx` (adjust only if your actual Vite source path differs) |

`api.js` already exposes `documentDownloadUrl()`, so no API-client change is needed.

## 1. Back up before replacing files

Run from PowerShell in `C:\Projects\rag-local`:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = ".\backup-docx-$stamp"
New-Item -ItemType Directory -Path $backup -Force | Out-Null

Copy-Item .\app\config.py $backup
Copy-Item .\app\api\routes.py $backup
Copy-Item .\app\ingestion\pipeline.py $backup
Copy-Item .\app\ingestion\pdf_loader.py $backup
Copy-Item .\frontend\src\App.jsx $backup
```

Extract the patch ZIP and copy the five replacement files to the destinations above.

## 2. Install / locate LibreOffice

Check whether `soffice.exe` is available:

```powershell
$lo = Get-Command soffice -ErrorAction SilentlyContinue
if ($lo) {
    $lo.Source
} elseif (Test-Path 'C:\Program Files\LibreOffice\program\soffice.exe') {
    'C:\Program Files\LibreOffice\program\soffice.exe'
} elseif (Test-Path 'C:\Program Files (x86)\LibreOffice\program\soffice.exe') {
    'C:\Program Files (x86)\LibreOffice\program\soffice.exe'
} else {
    'LibreOffice not found'
}
```

If LibreOffice is installed in a non-standard location, add its full executable path to the project's `.env` file:

```dotenv
LIBREOFFICE_PATH=C:\Program Files\LibreOffice\program\soffice.exe
```

The setting is optional when `soffice` is on PATH or installed in one of the standard Windows locations. The conversion timeout defaults to 180 seconds and can be overridden with `DOCX_CONVERSION_TIMEOUT_SECONDS`.

## 3. Python syntax check

Activate the project's virtual environment, then run:

```powershell
python -m py_compile app\config.py app\api\routes.py app\ingestion\pipeline.py app\ingestion\pdf_loader.py
```

No new Python package is required. LibreOffice is an external application prerequisite.

## 4. Test plan

1. Start the FastAPI backend and React frontend as usual.
2. Upload one existing PDF. Confirm its ingestion and page citations still work.
3. Upload a representative DOCX with multiple pages.
4. Confirm the API reports the original `.docx` filename as `source`.
5. Confirm the original is retained in `data\docx\`.
6. Confirm the temporary conversion directory `data\temp\docx_conversion\` is empty after ingestion completes.
7. Ask a question whose answer is present in the DOCX. The citation should use the original DOCX filename and a generated-PDF page number, for example `[Source: Business Proposal.docx, p. 3]`.
8. Click Download in the Documents list. Confirm the browser downloads the original `.docx` file.
9. Delete the DOCX from the UI. Confirm the original file and its indexed chunks are removed.
10. Run a smoke test against existing Markdown and TXT documents to confirm their behavior is unchanged.

## Important pagination note

DOCX does not contain fixed page pagination. The citation page is the page number in the PDF rendered by the installed LibreOffice version and its available fonts. It may differ from Microsoft Word pagination on another computer. The original DOCX remains the authoritative downloadable file.

## Scope intentionally left unchanged

- `app/db.py`
- `app/retrieval/vector_store.py`
- `app/rag/qa.py`
- existing Markdown and TXT ingestion paths
- chunk size, overlap, embedding model, vector schema and Phase 8 retrieval strategy
