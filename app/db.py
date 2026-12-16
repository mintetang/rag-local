
"""PostgreSQL connection and schema initialization for the local RAG application."""

import psycopg
from app.config import settings


def connect():
    return psycopg.connect(
        host=settings.pg_host,
        port=settings.pg_port,
        dbname=settings.pg_database,
        user=settings.pg_user,
        password=settings.pg_password,
        connect_timeout=5,
    )


def ensure_schema():
    schema = settings.pg_schema

    with connect() as conn:
        with conn.cursor() as cur:

            # ---------------------------------------------------------
            # 1. Schema
            # ---------------------------------------------------------
            cur.execute(
                f'CREATE SCHEMA IF NOT EXISTS "{schema}"'
            )

            # ---------------------------------------------------------
            # 2. Document categories
            #    Match the existing live PostgreSQL table structure.
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".document_categories (
                    id BIGINT NOT NULL PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

            # Ensure category ID 1 is General.
            # Do not overwrite any existing category.
            cur.execute(
                f"""
                INSERT INTO "{schema}".document_categories
                    (id, name, description)
                VALUES
                    (1, 'General', 'General documents')
                ON CONFLICT DO NOTHING
                """
            )

            cur.execute(
                f"""
                SELECT name
                FROM "{schema}".document_categories
                WHERE id = 1
                """
            )

            general_category = cur.fetchone()

            if general_category is None or general_category[0] != "General":
                raise RuntimeError(
                    "Category ID 1 must exist and have the name 'General'. "
                    "Please inspect document_categories before continuing."
                )

            # ---------------------------------------------------------
            # 3. Documents
            #    New documents default to General (category_id = 1).
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".documents (
                    source TEXT PRIMARY KEY,
                    category_id BIGINT NOT NULL DEFAULT 1,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    CONSTRAINT documents_category_id_fkey
                        FOREIGN KEY (category_id)
                        REFERENCES "{schema}".document_categories(id)
                        ON UPDATE NO ACTION
                        ON DELETE RESTRICT
                )
                """
            )

            # Add category_id only if it is missing.
            # Existing category assignments are not overwritten.
            cur.execute(
                f"""
                ALTER TABLE "{schema}".documents
                ADD COLUMN IF NOT EXISTS
                    category_id BIGINT NOT NULL DEFAULT 1
                """
            )

            # Ensure new document records receive the General category
            # unless an explicit category is supplied.
            cur.execute(
                f"""
                ALTER TABLE "{schema}".documents
                ALTER COLUMN category_id SET DEFAULT 1
                """
            )

            # Check whether the category foreign key already exists.
            cur.execute(
                """
                SELECT 1
                FROM pg_constraint AS c
                JOIN pg_class AS t
                    ON t.oid = c.conrelid
                JOIN pg_namespace AS n
                    ON n.oid = t.relnamespace
                WHERE n.nspname = %s
                  AND t.relname = 'documents'
                  AND c.conname = 'documents_category_id_fkey'
                  AND c.contype = 'f'
                """,
                (schema,),
            )

            if cur.fetchone() is None:
                cur.execute(
                    f"""
                    ALTER TABLE "{schema}".documents
                    ADD CONSTRAINT documents_category_id_fkey
                    FOREIGN KEY (category_id)
                    REFERENCES "{schema}".document_categories(id)
                    ON UPDATE NO ACTION
                    ON DELETE RESTRICT
                    """
                )

            # ---------------------------------------------------------
            # 4. Document chunks
            #    Preserve the existing 768-dimensional embeddings.
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".document_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL
                        REFERENCES "{schema}".documents(source)
                        ON UPDATE CASCADE
                        ON DELETE CASCADE,
                    page INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding VECTOR(768) NOT NULL
                )
                """
            )

            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS document_chunks_embedding_hnsw
                ON "{schema}".document_chunks
                USING hnsw (embedding vector_cosine_ops)
                """
            )

            # ---------------------------------------------------------
            # 5. Original document and companion PDF storage
            #    PDF / DOCX / TXT originals and DOCX view PDFs.
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".document_files (
                    file_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    document_source TEXT NOT NULL,
                    file_role TEXT NOT NULL
                        CHECK (file_role IN ('original', 'view_pdf')),
                    filename TEXT NOT NULL,
                    file_extension TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    file_data BYTEA NOT NULL,
                    file_size BIGINT NOT NULL
                        CHECK (file_size >= 0),
                    sha256 TEXT NOT NULL
                        CHECK (sha256 ~ '^[0-9a-fA-F]{{64}}$'),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    CONSTRAINT document_files_document_source_fkey
                        FOREIGN KEY (document_source)
                        REFERENCES "{schema}".documents(source)
                        ON UPDATE CASCADE
                        ON DELETE CASCADE,

                    CONSTRAINT document_files_source_role_unique
                        UNIQUE (document_source, file_role)
                )
                """
            )

            # ---------------------------------------------------------
            # 6. Conversations
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".conversations (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    title TEXT NOT NULL DEFAULT 'New chat',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

            # ---------------------------------------------------------
            # 7. Messages
            # ---------------------------------------------------------
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{schema}".messages (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    conversation_id UUID NOT NULL
                        REFERENCES "{schema}".conversations(id)
                        ON DELETE CASCADE,
                    role TEXT NOT NULL
                        CHECK (role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    sources JSONB NOT NULL DEFAULT '[]'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS messages_conversation_created_idx
                ON "{schema}".messages(conversation_id, created_at)
                """
            )

        conn.commit()