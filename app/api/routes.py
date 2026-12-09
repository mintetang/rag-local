from pathlib import Path
import json
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from app.config import settings

from app.api.dependencies import get_rag_qa, get_vector_store, get_embeddings
from app.api.schemas import (AskRequest, RetrieveRequest, UnifiedRetrieveRequest, ConversationCreate, ConversationRename, CategoryCreate, CategoryUpdate, DocumentCategoryUpdate)
from app.db import connect, ensure_schema
from app.ingestion.pipeline import ingest_pdf, ingest_docx, ingest_text_file, docx_page_view_path, create_docx_page_view
from app.rag.query_router import classify_query, metadata_answer
from app.profiling import profile_stage, set_profile_value

router = APIRouter()


def _schema():
    from app.config import settings
    return settings.pg_schema



@router.get("/health")
def health(vector_store=Depends(get_vector_store)):
    try:
        return {"status": "ok", "chunks": vector_store.count_chunks()}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload and index PDF, DOCX, TXT, or Markdown while retaining the original."""
    filename = Path(file.filename or "uploaded.pdf").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail="Supported formats are PDF, DOCX, TXT, and MD.")

    failure_label = "Document"
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        if suffix == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise HTTPException(status_code=400, detail="The uploaded file does not appear to be a valid PDF.")
            target_dir = Path(settings.pdf_dir).resolve()
            ingest_function = ingest_pdf
            failure_label = "PDF"
        elif suffix == ".docx":
            # DOCX is an OOXML ZIP package. Check both its ZIP integrity and
            # the main Word document part before retaining or indexing it.
            try:
                with ZipFile(BytesIO(content)) as archive:
                    bad_member = archive.testzip()
                    valid_docx = (
                        bad_member is None
                        and "[Content_Types].xml" in archive.namelist()
                        and "word/document.xml" in archive.namelist()
                    )
            except (BadZipFile, OSError):
                valid_docx = False
            if not valid_docx:
                raise HTTPException(status_code=400, detail="The uploaded file does not appear to be a valid DOCX document.")
            target_dir = Path(settings.docx_dir).resolve()
            ingest_function = ingest_docx
            failure_label = "DOCX"
        elif suffix in {".txt", ".md"}:
            target_dir = Path(settings.text_dir).resolve()
            ingest_function = ingest_text_file
            failure_label = "Markdown" if suffix == ".md" else "TXT"

        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = (target_dir / filename).resolve()
        if target_path.parent != target_dir:
            raise HTTPException(status_code=400, detail="Invalid document filename.")

        # Preserve a same-name original and DOCX page-view companion until
        # replacement ingestion succeeds.
        previous_content = target_path.read_bytes() if target_path.is_file() else None
        previous_companion = None
        companion_path = None
        if suffix == ".docx":
            companion_path = docx_page_view_path(target_path)
            previous_companion = companion_path.read_bytes() if companion_path.is_file() else None
        upload_temp = target_path.with_name(target_path.name + ".uploading")
        upload_temp.write_bytes(content)
        upload_temp.replace(target_path)

        try:
            return ingest_function(target_path)
        except Exception:
            if previous_content is not None:
                target_path.write_bytes(previous_content)
            elif target_path.exists():
                target_path.unlink()
            if companion_path is not None:
                if previous_companion is not None:
                    companion_path.parent.mkdir(parents=True, exist_ok=True)
                    companion_path.write_bytes(previous_companion)
                elif companion_path.exists():
                    companion_path.unlink()
            raise
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{failure_label} ingestion failed: {exc}")
    finally:
        await file.close()



# ---------------------------------------------------------------------------
# Document categories
# ---------------------------------------------------------------------------

@router.get("/categories")
def list_categories():
    schema = _schema()
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT c.id, c.name, c.description, c.created_at, '
                    f'COUNT(d.source)::int AS document_count '
                    f'FROM "{schema}".document_categories c '
                    f'LEFT JOIN "{schema}".documents d ON d.category_id=c.id '
                    f'GROUP BY c.id ORDER BY LOWER(c.name), c.id'
                )
                rows = cur.fetchall()
        return [
            {"id": r[0], "name": r[1], "description": r[2],
             "created_at": r[3], "document_count": r[4]}
            for r in rows
        ]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Category listing failed: {exc}")


@router.post("/categories", status_code=201)
def create_category(request: CategoryCreate):
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Category name cannot be blank.")
    schema = _schema()
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'INSERT INTO "{schema}".document_categories(name, description) '
                    f'VALUES (%s, %s) RETURNING id, name, description, created_at',
                    (name, request.description),
                )
                row = cur.fetchone()
            conn.commit()
        return {"id": row[0], "name": row[1], "description": row[2],
                "created_at": row[3], "document_count": 0}
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Category '{name}' already exists.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Category creation failed: {exc}")


@router.patch("/categories/{category_id}")
def update_category(category_id: int, request: CategoryUpdate):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Provide a category name or description to update.")
    if "name" in changes:
        if changes["name"] is None or not changes["name"].strip():
            raise HTTPException(status_code=400, detail="Category name cannot be blank.")
        changes["name"] = changes["name"].strip()

    assignments = ", ".join(f"{column} = %s" for column in changes)
    values = list(changes.values()) + [category_id]
    schema = _schema()
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'UPDATE "{schema}".document_categories SET {assignments} '
                    f'WHERE id = %s RETURNING id, name, description, created_at',
                    values,
                )
                row = cur.fetchone()
                if row:
                    cur.execute(
                        f'SELECT COUNT(*) FROM "{schema}".documents WHERE category_id=%s',
                        (category_id,),
                    )
                    document_count = cur.fetchone()[0]
            conn.commit()
        if not row:
            raise HTTPException(status_code=404, detail="Category not found.")
        return {"id": row[0], "name": row[1], "description": row[2],
                "created_at": row[3], "document_count": document_count}
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="A category with that name already exists.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Category update failed: {exc}")


@router.delete("/categories/{category_id}")
def delete_category(category_id: int):
    schema = _schema()
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT id, name FROM "{schema}".document_categories WHERE id=%s FOR UPDATE',
                    (category_id,),
                )
                category = cur.fetchone()
                if not category:
                    raise HTTPException(status_code=404, detail="Category not found.")
                cur.execute(
                    f'SELECT COUNT(*) FROM "{schema}".documents WHERE category_id=%s',
                    (category_id,),
                )
                count = cur.fetchone()[0]
                if count:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Cannot delete category '{category[1]}': {count} document(s) still use it.",
                    )
                cur.execute(
                    f'DELETE FROM "{schema}".document_categories WHERE id=%s',
                    (category_id,),
                )
            conn.commit()
        return {"id": category_id, "name": category[1], "result": "deleted"}
    except HTTPException:
        raise
    except ForeignKeyViolation:
        raise HTTPException(status_code=409, detail="Category is still referenced and cannot be deleted.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Category deletion failed: {exc}")


@router.patch("/documents/{source}/category")
def assign_document_category(source: str, request: DocumentCategoryUpdate):
    source = source.strip()
    if not source or "/" in source or "\\" in source or Path(source).name != source:
        raise HTTPException(status_code=400, detail="Invalid document source name. Provide an exact filename only.")
    schema = _schema()
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT name FROM "{schema}".document_categories WHERE id=%s',
                    (request.category_id,),
                )
                category = cur.fetchone()
                if not category:
                    raise HTTPException(status_code=404, detail="Category not found.")
                cur.execute(
                    f'UPDATE "{schema}".documents SET category_id=%s, updated_at=NOW() '
                    f'WHERE source=%s RETURNING source, category_id, updated_at',
                    (request.category_id, source),
                )
                row = cur.fetchone()
            conn.commit()
        if not row:
            raise HTTPException(status_code=404, detail=f"Document '{source}' is not indexed.")
        return {"source": row[0], "category_id": row[1],
                "category_name": category[0], "updated_at": row[2]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document category assignment failed: {exc}")




@router.patch("/documents/{source}/rename")
def rename_document(source: str, request: dict):
    """Rename an indexed document without re-indexing or regenerating embeddings."""
    source = source.strip()
    new_filename = str(request.get("new_filename") or "").strip()

    allowed_suffixes = {".pdf", ".docx", ".txt", ".md"}
    if (
        not source or Path(source).name != source or "/" in source or "\\" in source
        or Path(source).suffix.lower() not in allowed_suffixes
    ):
        raise HTTPException(status_code=400, detail="Invalid current document filename.")

    if (
        not new_filename or Path(new_filename).name != new_filename
        or "/" in new_filename or "\\" in new_filename
        or Path(new_filename).suffix.lower() not in allowed_suffixes
    ):
        raise HTTPException(status_code=400, detail="Invalid new document filename.")

    if Path(new_filename).suffix.lower() != Path(source).suffix.lower():
        raise HTTPException(status_code=400, detail="The filename extension must remain unchanged.")

    if new_filename == source:
        return {"source": source, "new_source": new_filename, "result": "unchanged"}

    suffix = Path(source).suffix.lower()
    if suffix == ".pdf":
        source_dir = Path(settings.pdf_dir).resolve()
    elif suffix == ".docx":
        source_dir = Path(settings.docx_dir).resolve()
    else:
        source_dir = Path(settings.text_dir).resolve()

    old_path = (source_dir / source).resolve()
    new_path = (source_dir / new_filename).resolve()
    if old_path.parent != source_dir or new_path.parent != source_dir:
        raise HTTPException(status_code=400, detail="Invalid document path.")
    if not old_path.is_file():
        raise HTTPException(status_code=404, detail="The original document file is not available on disk.")
    if new_path.exists():
        raise HTTPException(status_code=409, detail=f"A file named '{new_filename}' already exists.")

    old_companion = new_companion = None
    if suffix == ".docx":
        old_companion = docx_page_view_path(old_path)
        new_companion = docx_page_view_path(new_path)
        if new_companion.exists():
            raise HTTPException(status_code=409, detail="A DOCX page-view companion with the new filename already exists.")

    schema = _schema()
    file_moved = False
    companion_moved = False
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT category_id, created_at, updated_at FROM "{schema}".documents '
                    'WHERE source=%s FOR UPDATE',
                    (source,),
                )
                document = cur.fetchone()
                if not document:
                    raise HTTPException(status_code=404, detail=f"Document '{source}' is not indexed.")

                cur.execute(
                    f'SELECT 1 FROM "{schema}".documents WHERE source=%s',
                    (new_filename,),
                )
                if cur.fetchone():
                    raise HTTPException(status_code=409, detail=f"A document named '{new_filename}' is already indexed.")

                # Insert the replacement parent row first because document_chunks.source
                # references documents.source without ON UPDATE CASCADE.
                cur.execute(
                    f'INSERT INTO "{schema}".documents(source, category_id, created_at, updated_at) '
                    'VALUES (%s, %s, %s, NOW())',
                    (new_filename, document[0], document[1]),
                )

                old_path.replace(new_path)
                file_moved = True

                if old_companion and old_companion.is_file():
                    old_companion.replace(new_companion)
                    companion_moved = True

                # Only the source key changes; chunk IDs, content, page numbers,
                # chunk indexes, and embedding vectors remain untouched.
                cur.execute(
                    f'UPDATE "{schema}".document_chunks SET source=%s WHERE source=%s',
                    (new_filename, source),
                )

                # Keep historical chat citations aligned with the renamed source.
                cur.execute(
                    f'SELECT id, sources FROM "{schema}".messages WHERE sources IS NOT NULL'
                )
                for message_id, sources in cur.fetchall():
                    if not isinstance(sources, list):
                        continue
                    changed = False
                    updated_sources = []
                    for item in sources:
                        if isinstance(item, dict):
                            updated = dict(item)
                            for key in ("source", "filename", "name"):
                                if updated.get(key) == source:
                                    updated[key] = new_filename
                                    changed = True
                            updated_sources.append(updated)
                        else:
                            updated_sources.append(item)
                    if changed:
                        cur.execute(
                            f'UPDATE "{schema}".messages SET sources=%s::jsonb WHERE id=%s',
                            (json.dumps(updated_sources), message_id),
                        )

                cur.execute(
                    f'DELETE FROM "{schema}".documents WHERE source=%s',
                    (source,),
                )
            conn.commit()

        return {"source": source, "new_source": new_filename, "result": "renamed"}
    except HTTPException:
        if file_moved and new_path.exists():
            new_path.replace(old_path)
        if companion_moved and new_companion and new_companion.exists():
            new_companion.replace(old_companion)
        raise
    except Exception as exc:
        if file_moved and new_path.exists():
            new_path.replace(old_path)
        if companion_moved and new_companion and new_companion.exists():
            new_companion.replace(old_companion)
        raise HTTPException(status_code=500, detail=f"Document rename failed: {exc}")


@router.get("/documents")
def list_documents(vector_store=Depends(get_vector_store)):
    try:
        return vector_store.list_documents()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))




@router.get("/documents/search")
def search_document_content(
    q: str = Query(..., min_length=1, max_length=200, description="Literal keyword or phrase"),
    vector_store=Depends(get_vector_store),
):
    """Search indexed document text; does not invoke semantic retrieval or LLM generation."""
    term = q.strip()
    if not term:
        raise HTTPException(status_code=400, detail="Enter a keyword or phrase.")
    try:
        results = vector_store.search_document_content(term)
        return {"query": term, "results": results, "document_count": len(results)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/documents/content")
def get_document_content(
    source: str = Query(..., min_length=1, description="Exact indexed document filename"),
    vector_store=Depends(get_vector_store),
):
    """Return every indexed chunk for one exact document filename, in page order."""
    source = source.strip()
    if not source or "/" in source or "\\" in source or Path(source).name != source:
        raise HTTPException(status_code=400, detail="Invalid document source name. Provide an exact filename only.")

    try:
        if not vector_store.document_exists(source):
            raise HTTPException(status_code=404, detail=f"Document '{source}' is not indexed.")

        chunks = vector_store.chunks_for_source_content(source)
        # Defense in depth: never return content from a different source.
        if any(item.get("source") != source for item in chunks):
            raise HTTPException(status_code=500, detail="Document retrieval returned a source mismatch.")

        return {
            "source": source,
            "document_exists": True,
            "chunk_count": len(chunks),
            "chunks": chunks,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document content retrieval failed: {exc}")


@router.get("/documents/{source}/text")
def get_document_text_for_editing(source: str, vector_store=Depends(get_vector_store)):
    """Return the original full text of an indexed TXT file for editing."""
    if Path(source).name != source or Path(source).suffix.lower() != ".txt":
        raise HTTPException(status_code=400, detail="Only TXT documents can be edited.")
    source_dir = Path(settings.text_dir).resolve()
    original_path = (source_dir / source).resolve()
    if original_path.parent != source_dir:
        raise HTTPException(status_code=400, detail="Invalid document path.")
    if not vector_store.document_exists(source):
        raise HTTPException(status_code=404, detail="Document is not indexed.")
    if not original_path.is_file():
        raise HTTPException(status_code=404, detail="The original TXT file is not available.")
    try:
        raw = original_path.read_bytes()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("utf-16")
        return {"source": source, "content": content}
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="The TXT file encoding is not supported for editing.")


@router.patch("/documents/{source}/text")
def update_document_text(source: str, request: dict, vector_store=Depends(get_vector_store)):
    """Replace a TXT file's content and re-index only that document."""
    if Path(source).name != source or Path(source).suffix.lower() != ".txt":
        raise HTTPException(status_code=400, detail="Only TXT documents can be edited.")
    content = request.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=400, detail="Document content cannot be empty.")

    source_dir = Path(settings.text_dir).resolve()
    original_path = (source_dir / source).resolve()
    if original_path.parent != source_dir:
        raise HTTPException(status_code=400, detail="Invalid document path.")
    if not vector_store.document_exists(source):
        raise HTTPException(status_code=404, detail="Document is not indexed.")
    if not original_path.is_file():
        raise HTTPException(status_code=404, detail="The original TXT file is not available.")

    previous_content = original_path.read_bytes()
    staging_path = original_path.with_name(original_path.name + ".editing")
    try:
        staging_path.write_text(content, encoding="utf-8", newline="")
        staging_path.replace(original_path)
        result = ingest_text_file(original_path)
        return {
            "source": source,
            "result": "updated",
            "chunks_created": result.get("chunks_created"),
            "message": "TXT content updated and re-indexed successfully.",
        }
    except Exception as exc:
        try:
            original_path.write_bytes(previous_content)
        except Exception as restore_exc:
            raise HTTPException(status_code=500, detail=f"TXT update failed ({exc}); restoring the original file also failed ({restore_exc}).") from exc
        raise HTTPException(status_code=500, detail=f"TXT update failed; original file was restored: {exc}") from exc
    finally:
        if staging_path.exists():
            staging_path.unlink()


@router.get("/documents/{source}/download")
def download_document(source: str, vector_store=Depends(get_vector_store)):
    """Download the original uploaded document."""
    if Path(source).name != source or Path(source).suffix.lower() not in {".pdf", ".docx", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail="Invalid document source name.")
    try:
        if not vector_store.document_exists(source):
            raise HTTPException(status_code=404, detail="Document is not indexed.")

        suffix = Path(source).suffix.lower()
        if suffix == ".pdf":
            source_dir = Path(settings.pdf_dir).resolve()
            media_type = "application/pdf"
        elif suffix == ".docx":
            source_dir = Path(settings.docx_dir).resolve()
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        else:
            source_dir = Path(settings.text_dir).resolve()
            media_type = "text/markdown; charset=utf-8" if suffix == ".md" else "text/plain; charset=utf-8"

        original_path = (source_dir / source).resolve()
        if original_path.parent != source_dir or not original_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="The original uploaded document is not available on disk.",
            )

        return FileResponse(path=str(original_path), media_type=media_type, filename=source)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document download failed: {exc}")


@router.get("/documents/{source}/view")
def view_document(source: str, vector_store=Depends(get_vector_store)):
    """Open a PDF or a DOCX page-view companion inline; #page=N selects a page."""
    if Path(source).name != source or Path(source).suffix.lower() not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX sources can be viewed.")

    try:
        if not vector_store.document_exists(source):
            raise HTTPException(status_code=404, detail="Document is not indexed.")

        suffix = Path(source).suffix.lower()
        if suffix == ".pdf":
            source_dir = Path(settings.pdf_dir).resolve()
            view_path = (source_dir / source).resolve()
            allowed_parent = source_dir
            error_detail = "The original PDF document is not available on disk."
        else:
            source_dir = Path(settings.docx_dir).resolve()
            original_path = (source_dir / source).resolve()
            if original_path.parent != source_dir or not original_path.is_file():
                raise HTTPException(status_code=404, detail="The original DOCX document is not available on disk.")
            # Older indexed DOCX files may predate retained companions. Create
            # the companion on first view without re-indexing or duplicating chunks.
            view_path = docx_page_view_path(original_path)
            if not view_path.is_file():
                view_path = create_docx_page_view(original_path)
            allowed_parent = (source_dir / ".page_views").resolve()
            error_detail = "The DOCX page-view PDF is not available."

        if view_path.parent != allowed_parent or not view_path.is_file():
            raise HTTPException(status_code=404, detail=error_detail)

        from urllib.parse import quote
        headers = {"Content-Disposition": f"inline; filename*=UTF-8''{quote(view_path.name)}"}
        return FileResponse(path=str(view_path), media_type="application/pdf", headers=headers)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document view failed: {exc}")


@router.delete("/documents/{source}")
def delete_document(source: str, vector_store=Depends(get_vector_store)):
    # Preserve deletion behavior for any previously indexed source type (e.g.
    # Markdown/TXT); only PDF and DOCX have retained original files here.
    if Path(source).name != source:
        raise HTTPException(status_code=400, detail="Invalid document source name.")
    try:
        result = vector_store.delete_document(source)
        if result == "deleted":
            suffix = Path(source).suffix.lower()
            if suffix in {".pdf", ".docx", ".txt", ".md"}:
                if suffix == ".pdf":
                    source_dir = Path(settings.pdf_dir).resolve()
                elif suffix == ".docx":
                    source_dir = Path(settings.docx_dir).resolve()
                else:
                    source_dir = Path(settings.text_dir).resolve()
                original_path = (source_dir / source).resolve()
                if original_path.parent == source_dir and original_path.is_file():
                    original_path.unlink()
                if suffix == ".docx":
                    companion_path = docx_page_view_path(original_path)
                    if companion_path.is_file():
                        companion_path.unlink()
        return {"source": source, "result": result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/retrieve")
def retrieve(request: RetrieveRequest, vector_store=Depends(get_vector_store), embeddings=Depends(get_embeddings)):
    """Legacy vector-only retrieval endpoint; response shape is preserved."""
    try:
        query_embedding = embeddings.embed_text(request.query)
        return vector_store.search(
            query_embedding=query_embedding,
            top_k=request.top_k,
            source=request.source,
            min_similarity=request.min_similarity,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retrieval failed: {exc}")


@router.post("/retrieve/unified")
def retrieve_unified(
    request: UnifiedRetrieveRequest,
    rag_qa=Depends(get_rag_qa),
):
    """Unified evidence retrieval without LLM answer generation."""
    try:
        return rag_qa.retrieve(
            query=request.query,
            top_k=request.top_k,
            source=request.source,
            min_similarity=request.min_similarity,
            strategy=request.strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unified retrieval failed: {exc}")


@router.get("/search/exact")
def search_exact(
    term: str = Query(..., min_length=1, description="Exact word or phrase to find"),
    source: str | None = Query(default=None, description="Optional exact document filename filter"),
    vector_store=Depends(get_vector_store),
):
    """Return every exact word/phrase match without vector thresholds or top-K limits."""
    try:
        return vector_store.search_exact(term=term, source=source)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Exact search failed: {exc}")


@router.post("/conversations")
def create_conversation(request: ConversationCreate):
    ensure_schema()
    schema = _schema()
    title = (request.title or "New chat").strip()[:200] or "New chat"
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'INSERT INTO "{schema}".conversations(title) VALUES (%s) RETURNING id, title, created_at, updated_at', (title,))
            row = cur.fetchone()
        conn.commit()
    return {"id": str(row[0]), "title": row[1], "created_at": row[2], "updated_at": row[3]}


@router.get("/conversations")
def list_conversations():
    ensure_schema()
    schema = _schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'''SELECT c.id, c.title, c.created_at, c.updated_at,
                COUNT(m.id) AS message_count
                FROM "{schema}".conversations c LEFT JOIN "{schema}".messages m ON m.conversation_id=c.id
                GROUP BY c.id ORDER BY c.updated_at DESC''')
            rows = cur.fetchall()
    return [{"id": str(r[0]), "title": r[1], "created_at": r[2], "updated_at": r[3], "message_count": r[4]} for r in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: UUID):
    ensure_schema()
    schema = _schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'SELECT id, title, created_at, updated_at FROM "{schema}".conversations WHERE id=%s', (conversation_id,))
            c = cur.fetchone()
            if not c:
                raise HTTPException(status_code=404, detail="Conversation not found")
            cur.execute(f'''SELECT id, role, content, sources, created_at FROM "{schema}".messages
                WHERE conversation_id=%s ORDER BY created_at, id''', (conversation_id,))
            msgs = cur.fetchall()
    return {"id": str(c[0]), "title": c[1], "created_at": c[2], "updated_at": c[3],
            "messages": [{"id": str(m[0]), "role": m[1], "content": m[2], "sources": m[3] or [], "created_at": m[4]} for m in msgs]}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: UUID, request: ConversationRename):
    ensure_schema()
    schema = _schema()
    title = request.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be blank")
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'UPDATE "{schema}".conversations SET title=%s, updated_at=NOW() WHERE id=%s RETURNING id, title, updated_at', (title, conversation_id))
            row = cur.fetchone()
        conn.commit()
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"id": str(row[0]), "title": row[1], "updated_at": row[2]}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: UUID):
    ensure_schema()
    schema = _schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'DELETE FROM "{schema}".conversations WHERE id=%s', (conversation_id,))
            deleted = cur.rowcount
        conn.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"id": str(conversation_id), "result": "deleted"}


@router.post("/ask")
def ask(request: AskRequest, rag_qa=Depends(get_rag_qa), vector_store=Depends(get_vector_store)):
    with profile_stage("route.conversation_prepare_db"):
        ensure_schema()
        schema = _schema()
        question = request.question.strip()
        conversation_id = request.conversation_id
        # Create an automatic conversation if the caller hasn't selected one.
        with connect() as conn:
            with conn.cursor() as cur:
                if conversation_id:
                    cur.execute(f'SELECT title FROM "{schema}".conversations WHERE id=%s', (conversation_id,))
                    existing = cur.fetchone()
                    if not existing:
                        raise HTTPException(status_code=404, detail="Conversation not found")
                    if existing[0] == "New chat":
                        title = question[:60] + ("..." if len(question) > 60 else "")
                        cur.execute(f'UPDATE "{schema}".conversations SET title=%s WHERE id=%s', (title or "New chat", conversation_id))
                else:
                    title = question[:60] + ("..." if len(question) > 60 else "")
                    cur.execute(f'INSERT INTO "{schema}".conversations(title) VALUES (%s) RETURNING id', (title or "New chat",))
                    conversation_id = cur.fetchone()[0]
                cur.execute(f'INSERT INTO "{schema}".messages(conversation_id, role, content) VALUES (%s, %s, %s)', (conversation_id, "user", question))
                cur.execute(f'UPDATE "{schema}".conversations SET updated_at=NOW() WHERE id=%s', (conversation_id,))
            conn.commit()
    set_profile_value("question_characters", len(question))
    try:
        with profile_stage("route.query_document_listing"):
            documents = vector_store.list_documents()
        with profile_stage("route.query_classification"):
            intent = classify_query(question, documents=documents)
        set_profile_value("classified_intent", intent)
        if intent in {
            "list_documents", "count_documents", "count_chunks",
            "count_chunks_for_document", "document_stats", "document_exists",
        }:
            with profile_stage("route.metadata_answer"):
                result = metadata_answer(question, intent, vector_store)
        else:
            with profile_stage("route.rag_qa_call"):
                result = rag_qa.ask(question=question, top_k=request.top_k, source=request.source, min_similarity=request.min_similarity)
            result["route"] = "exact_search" if intent == "exact_search" else "knowledge"
    except Exception as exc:
        answer = f"RAG query failed: {exc}"
        with profile_stage("route.error_persistence_db"):
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(f'INSERT INTO "{schema}".messages(conversation_id, role, content) VALUES (%s, %s, %s)', (conversation_id, "assistant", answer))
                    cur.execute(f'UPDATE "{schema}".conversations SET updated_at=NOW() WHERE id=%s', (conversation_id,))
                conn.commit()
        raise HTTPException(status_code=500, detail=answer)
    with profile_stage("route.assistant_persistence_db"):
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'INSERT INTO "{schema}".messages(conversation_id, role, content, sources) VALUES (%s, %s, %s, %s::jsonb)',
                            (conversation_id, "assistant", result.get("answer", ""), json.dumps(result.get("sources", []))))
                cur.execute(f'UPDATE "{schema}".conversations SET updated_at=NOW() WHERE id=%s', (conversation_id,))
            conn.commit()
    result["conversation_id"] = str(conversation_id)
    return result

