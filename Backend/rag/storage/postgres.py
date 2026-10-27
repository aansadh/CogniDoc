from pathlib import Path

from psycopg_pool import AsyncConnectionPool


class PostgresDatabase:
    """Owns the asynchronous PostgreSQL connection pool and schema setup."""

    def __init__(self, dsn: str, *, min_size: int = 1, max_size: int = 10):
        self._pool = AsyncConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            open=False,
            kwargs={"autocommit": True},
        )

    @property
    def pool(self) -> AsyncConnectionPool:
        return self._pool

    async def start(self, migration_path: Path | None = None) -> None:
        await self._pool.open()
        await self._pool.wait()
        migration = migration_path or Path(__file__).parents[2] / "infra" / "postgres" / "migrations" / "001_rag_chunks.sql"
        sql = migration.read_text(encoding="utf-8")
        async with self._pool.connection() as connection:
            for statement in sql.split(";"):
                if statement.strip():
                    await connection.execute(statement)

    async def ensure_embedding_profile(self, profile: str) -> None:
        """Prevent silently mixing vectors created by different model profiles."""
        async with self._pool.connection() as connection:
            async with connection.transaction():
                await connection.execute(
                    "INSERT INTO rag_index_profile (singleton, profile) VALUES (true, %s) ON CONFLICT (singleton) DO NOTHING",
                    (profile,),
                )
                cursor = await connection.execute(
                    "SELECT profile FROM rag_index_profile WHERE singleton = true FOR UPDATE"
                )
                row = await cursor.fetchone()
                active_profile = row[0]
                if active_profile != profile:
                    cursor = await connection.execute("SELECT EXISTS (SELECT 1 FROM rag_chunks)")
                    has_chunks = (await cursor.fetchone())[0]
                    if has_chunks:
                        raise RuntimeError(
                            "The configured embedding profile differs from the indexed profile. "
                            "Re-embed/rebuild the RAG index before switching models."
                        )
                    await connection.execute(
                        "UPDATE rag_index_profile SET profile = %s WHERE singleton = true",
                        (profile,),
                    )

    async def close(self) -> None:
        await self._pool.close()
