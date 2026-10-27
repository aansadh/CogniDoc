CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_textsearch;

CREATE TABLE IF NOT EXISTS rag_chunks (
    chunk_id text PRIMARY KEY,
    document_id text NOT NULL,
    session_id text NOT NULL,
    file_id text NOT NULL,
    source_name text NOT NULL,
    source_uri text NOT NULL,
    source_type text NOT NULL,
    content text NOT NULL,
    heading_path text[] NOT NULL DEFAULT '{}',
    locator jsonb NOT NULL DEFAULT '{}'::jsonb,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    ordinal integer NOT NULL,
    embedding vector NOT NULL,
    embedding_dimension integer NOT NULL,
    embedding_profile text NOT NULL,
    search_text text GENERATED ALWAYS AS (
        coalesce(array_to_string(heading_path, ' '), '') || ' ' || content
    ) STORED,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT rag_chunks_embedding_dimension_positive CHECK (embedding_dimension > 0)
);

CREATE TABLE IF NOT EXISTS rag_index_profile (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    profile text NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_conversation_turns (
    turn_id bigserial PRIMARY KEY,
    session_id text NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS rag_chunks_session_file_idx
    ON rag_chunks (session_id, file_id);
CREATE INDEX IF NOT EXISTS rag_chunks_embedding_hnsw_idx
    ON rag_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS rag_chunks_bm25_idx
    ON rag_chunks USING bm25 (search_text)
    WITH (text_config = 'english');
CREATE INDEX IF NOT EXISTS rag_conversation_turns_recent_idx
    ON rag_conversation_turns (session_id, turn_id DESC);
