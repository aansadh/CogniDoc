from collections.abc import Sequence

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from rag.domain.models import ChatTurn


class ConversationRepository:
    """Stores session-scoped turns for bounded query-time context rehydration."""

    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def load_recent(self, session_id: str, *, limit: int) -> list[ChatTurn]:
        if limit < 1:
            return []
        async with self._pool.connection() as connection:
            async with connection.cursor(row_factory=dict_row) as cursor:
                await cursor.execute(
                    """
                    SELECT role, content FROM (
                        SELECT role, content, turn_id
                        FROM rag_conversation_turns
                        WHERE session_id = %s
                        ORDER BY turn_id DESC
                        LIMIT %s
                    ) recent
                    ORDER BY turn_id ASC
                    """,
                    (session_id, limit),
                )
                rows = await cursor.fetchall()
        return [ChatTurn(role=row["role"], content=row["content"]) for row in rows]

    async def append(self, session_id: str, turns: Sequence[ChatTurn]) -> None:
        if not turns:
            return
        async with self._pool.connection() as connection:
            async with connection.transaction():
                await connection.executemany(
                    "INSERT INTO rag_conversation_turns (session_id, role, content) VALUES (%s, %s, %s)",
                    [(session_id, turn.role, turn.content) for turn in turns],
                )
                # Keep a bounded server-side tail; older information is intentionally
                # trimmed instead of silently summarized as source evidence.
                await connection.execute(
                    """
                    DELETE FROM rag_conversation_turns
                    WHERE session_id = %s AND turn_id NOT IN (
                        SELECT turn_id FROM rag_conversation_turns
                        WHERE session_id = %s ORDER BY turn_id DESC LIMIT 40
                    )
                    """,
                    (session_id, session_id),
                )

    async def delete_session(self, session_id: str) -> int:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "DELETE FROM rag_conversation_turns WHERE session_id = %s RETURNING turn_id",
                (session_id,),
            )
            return len(await cursor.fetchall())
