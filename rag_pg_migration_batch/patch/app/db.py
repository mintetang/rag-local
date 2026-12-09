"""PostgreSQL connection and schema initialization for the local RAG application."""
import psycopg
from app.config import settings


def connect():
    return psycopg.connect(
        host=settings.pg_host, port=settings.pg_port, dbname=settings.pg_database,
        user=settings.pg_user, password=settings.pg_password, connect_timeout=5,
    )


def ensure_schema():
    schema = settings.pg_schema
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            cur.execute(f'''CREATE TABLE IF NOT EXISTS "{schema}".documents (
                source TEXT PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )''')
            cur.execute(f'''CREATE TABLE IF NOT EXISTS "{schema}".document_chunks (
                chunk_id TEXT PRIMARY KEY,
                source TEXT NOT NULL REFERENCES "{schema}".documents(source) ON DELETE CASCADE,
                page INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding VECTOR(768) NOT NULL
            )''')
            cur.execute(f'''CREATE INDEX IF NOT EXISTS document_chunks_embedding_hnsw
                ON "{schema}".document_chunks USING hnsw (embedding vector_cosine_ops)''')
            cur.execute(f'''CREATE TABLE IF NOT EXISTS "{schema}".conversations (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )''')
            cur.execute(f'''CREATE TABLE IF NOT EXISTS "{schema}".messages (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                conversation_id UUID NOT NULL REFERENCES "{schema}".conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
                content TEXT NOT NULL,
                sources JSONB NOT NULL DEFAULT '[]'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )''')
            cur.execute(f'''CREATE INDEX IF NOT EXISTS messages_conversation_created_idx
                ON "{schema}".messages(conversation_id, created_at)''')
        conn.commit()
