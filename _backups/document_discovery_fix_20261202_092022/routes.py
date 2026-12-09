from pathlib import Path
import json
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.config import settings

from app.api.dependencies import get_rag_qa, get_vector_store, get_embeddings
from app.api.schemas import AskRequest, RetrieveRequest, ConversationCreate, ConversationRename
from app.db import connect, ensure_schema
from app.ingestion.pipeline import ingest_pdf, ingest_docx, ingest_text_file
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

        # Preserve a same-name original until replacement ingestion succeeds.
        previous_content = target_path.read_bytes() if target_path.is_file() else None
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
            raise
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{failure_label} ingestion failed: {exc}")
    finally:
        await file.close()


@router.get("/documents")
def list_documents(vector_store=Depends(get_vector_store)):
    try:
        return vector_store.list_documents()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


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
        return {"source": source, "result": result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/retrieve")
def retrieve(request: RetrieveRequest, vector_store=Depends(get_vector_store), embeddings=Depends(get_embeddings)):
    try:
        query_embedding = embeddings.embed_text(request.query)
        return vector_store.search(query_embedding=query_embedding, top_k=request.top_k,
                                 source=request.source, min_similarity=request.min_similarity)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retrieval failed: {exc}")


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

