from collections.abc import Sequence
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from rag.domain.models import Chunk, SearchHit


class PostgresChunkRepository:
    """Stores source chunks and retrieves them through PostgreSQL indexes."""

    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def replace_document_chunks(
        self,
        chunks: Sequence[Chunk],
        embeddings: Sequence[Sequence[float]],
        *,
        embedding_profile: str,
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Each chunk must have exactly one embedding")
        if chunks and len({(chunk.session_id, chunk.file_id) for chunk in chunks}) != 1:
            raise ValueError("A document replacement must belong to one session and file")

        async with self._pool.connection() as connection:
            async with connection.transaction():
                if chunks:
                    await connection.execute(
                        "DELETE FROM rag_chunks WHERE session_id = %s AND file_id = %s",
                        (chunks[0].session_id, chunks[0].file_id),
                    )
                await connection.executemany(
                    """
                    INSERT INTO rag_chunks (
                        chunk_id, document_id, session_id, file_id, source_name,
                        source_uri, source_type, content, heading_path, locator,
                        metadata, ordinal, embedding, embedding_dimension,
                        embedding_profile
                    ) VALUES (
                        %(chunk_id)s, %(document_id)s, %(session_id)s, %(file_id)s,
                        %(source_name)s, %(source_uri)s, %(source_type)s, %(content)s,
                        %(heading_path)s, %(locator)s::jsonb, %(metadata)s::jsonb,
                        %(ordinal)s, %(embedding)s::vector, %(embedding_dimension)s,
                        %(embedding_profile)s
                    )
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        document_id = excluded.document_id,
                        session_id = excluded.session_id,
                        file_id = excluded.file_id,
                        source_name = excluded.source_name,
                        source_uri = excluded.source_uri,
                        source_type = excluded.source_type,
                        content = excluded.content,
                        heading_path = excluded.heading_path,
                        locator = excluded.locator,
                        metadata = excluded.metadata,
                        ordinal = excluded.ordinal,
                        embedding = excluded.embedding,
                        embedding_dimension = excluded.embedding_dimension,
                        embedding_profile = excluded.embedding_profile
                    """,
                    [self._chunk_parameters(chunk, embedding, embedding_profile) for chunk, embedding in zip(chunks, embeddings)],
                )

    async def dense_search(
        self,
        query_embedding: Sequence[float],
        *,
        session_id: str,
        profile: str,
        limit: int,
    ) -> list[SearchHit]:
        self._validate_limit(limit)
        vector = self._vector_literal(query_embedding)
        async with self._pool.connection() as connection:
            async with connection.transaction():
                await connection.execute("SET LOCAL hnsw.iterative_scan = strict_order")
                async with connection.cursor(row_factory=dict_row) as cursor:
                    await cursor.execute(
                        """
                        SELECT rag_chunks.*, 1 - (embedding <=> %s::vector) AS score
                        FROM rag_chunks
                        WHERE session_id = %s AND embedding_profile = %s
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s
                        """,
                        (vector, session_id, profile, vector, limit),
                    )
                    rows = await cursor.fetchall()
        return [self._hit(row, "dense", rank) for rank, row in enumerate(rows, start=1)]

    async def bm25_search(self, query: str, *, session_id: str, limit: int) -> list[SearchHit]:
        self._validate_limit(limit)
        async with self._pool.connection() as connection:
            async with connection.cursor(row_factory=dict_row) as cursor:
                await cursor.execute(
                    """
                    SELECT rag_chunks.*,
                           -(search_text <@> to_bm25query(%s, 'rag_chunks_bm25_idx')) AS score
                    FROM rag_chunks
                    WHERE session_id = %s
                    ORDER BY search_text <@> to_bm25query(%s, 'rag_chunks_bm25_idx')
                    LIMIT %s
                    """,
                    (query, session_id, query, limit),
                )
                rows = await cursor.fetchall()
        return [self._hit(row, "bm25", rank) for rank, row in enumerate(rows, start=1)]

    async def get_chunks(self, chunk_ids: Sequence[str], *, session_id: str) -> list[Chunk]:
        if not chunk_ids:
            return []
        async with self._pool.connection() as connection:
            async with connection.cursor(row_factory=dict_row) as cursor:
                await cursor.execute(
                    "SELECT * FROM rag_chunks WHERE session_id = %s AND chunk_id = ANY(%s)",
                    (session_id, list(chunk_ids)),
                )
                rows = await cursor.fetchall()
        chunks = {row["chunk_id"]: self._chunk(row) for row in rows}
        return [chunks[chunk_id] for chunk_id in chunk_ids if chunk_id in chunks]

    async def delete_document(self, *, session_id: str, file_id: str) -> int:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "DELETE FROM rag_chunks WHERE session_id = %s AND file_id = %s RETURNING chunk_id",
                (session_id, file_id),
            )
            return len(await cursor.fetchall())

    async def delete_session(self, *, session_id: str) -> int:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "DELETE FROM rag_chunks WHERE session_id = %s RETURNING chunk_id",
                (session_id,),
            )
            return len(await cursor.fetchall())

    @staticmethod
    def _chunk_parameters(chunk: Chunk, embedding: Sequence[float], profile: str) -> dict[str, Any]:
        import json

        return {
            "chunk_id": chunk.chunk_id,
            "document_id": chunk.document_id,
            "session_id": chunk.session_id,
            "file_id": chunk.file_id,
            "source_name": chunk.source_name,
            "source_uri": chunk.source_uri,
            "source_type": chunk.source_type,
            "content": chunk.text,
            "heading_path": list(chunk.heading_path),
            "locator": json.dumps(chunk.locator),
            "metadata": json.dumps(chunk.metadata),
            "ordinal": chunk.ordinal,
            "embedding": PostgresChunkRepository._vector_literal(embedding),
            "embedding_dimension": len(embedding),
            "embedding_profile": profile,
        }

    @staticmethod
    def _vector_literal(values: Sequence[float]) -> str:
        if not values:
            raise ValueError("Embedding vector cannot be empty")
        return "[" + ",".join(f"{float(value):.9g}" for value in values) + "]"

    @staticmethod
    def _validate_limit(limit: int) -> None:
        if limit < 1:
            raise ValueError("Search limit must be positive")

    @classmethod
    def _hit(cls, row: dict[str, Any], channel: str, rank: int) -> SearchHit:
        return SearchHit(chunk=cls._chunk(row), channel=channel, rank=rank, score=float(row["score"]))

    @staticmethod
    def _chunk(row: dict[str, Any]) -> Chunk:
        return Chunk(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            session_id=row["session_id"],
            file_id=row["file_id"],
            source_name=row["source_name"],
            source_uri=row["source_uri"],
            source_type=row["source_type"],
            text=row["content"],
            heading_path=tuple(row["heading_path"] or ()),
            locator=row["locator"] or {},
            ordinal=row["ordinal"],
            metadata=row["metadata"] or {},
        )
