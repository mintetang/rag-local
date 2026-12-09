from pathlib import Path
import tempfile
import json
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.api.dependencies import get_rag_qa, get_vector_store, get_embeddings
from app.api.schemas import AskRequest, RetrieveRequest, ConversationCreate, ConversationRename
from app.db import connect, ensure_schema
from app.ingestion.pipeline import ingest_pdf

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
    filename = file.filename or "uploaded.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / Path(filename).name
            pdf_path.write_bytes(content)
            return ingest_pdf(pdf_path)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF ingestion failed: {exc}")


@router.get("/documents")
def list_documents(vector_store=Depends(get_vector_store)):
    try:
        return vector_store.list_documents()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/documents/{source}")
def delete_document(source: str, vector_store=Depends(get_vector_store)):
    try:
        return {"source": source, "result": vector_store.delete_document(source)}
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
def ask(request: AskRequest, rag_qa=Depends(get_rag_qa)):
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
    try:
        result = rag_qa.ask(question=question, top_k=request.top_k, source=request.source, min_similarity=request.min_similarity)
    except Exception as exc:
        answer = f"RAG query failed: {exc}"
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f'INSERT INTO "{schema}".messages(conversation_id, role, content) VALUES (%s, %s, %s)', (conversation_id, "assistant", answer))
                cur.execute(f'UPDATE "{schema}".conversations SET updated_at=NOW() WHERE id=%s', (conversation_id,))
            conn.commit()
        raise HTTPException(status_code=500, detail=answer)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'INSERT INTO "{schema}".messages(conversation_id, role, content, sources) VALUES (%s, %s, %s, %s::jsonb)',
                        (conversation_id, "assistant", result.get("answer", ""), json.dumps(result.get("sources", []))))
            cur.execute(f'UPDATE "{schema}".conversations SET updated_at=NOW() WHERE id=%s', (conversation_id,))
        conn.commit()
    result["conversation_id"] = str(conversation_id)
    return result

