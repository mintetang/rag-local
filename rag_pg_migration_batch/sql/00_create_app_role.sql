-- Run this as a PostgreSQL administrator in the vectordb database.
-- Replace the password below with a strong, private password before executing.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_local_app') THEN
        CREATE ROLE rag_local_app LOGIN PASSWORD 'REPLACE_WITH_STRONG_PASSWORD';
    ELSE
        ALTER ROLE rag_local_app WITH LOGIN PASSWORD 'REPLACE_WITH_STRONG_PASSWORD';
    END IF;
END
$$;
GRANT CONNECT, CREATE ON DATABASE vectordb TO rag_local_app;
