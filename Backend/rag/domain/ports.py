from collections.abc import Sequence
from typing import Protocol

from rag.domain.models import CanonicalDocument, Chunk, SearchHit


class SourceAdapter(Protocol):
    """Converts one external source into the canonical document model."""

    source_type: str

    def load(self, source: str | bytes, *, document_id: str, source_name: str) -> CanonicalDocument: ...


class Embedder(Protocol):
    """Embeds normalized passages and queries using a versioned model profile."""

    @property
    def profile(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class ChunkRepository(Protocol):
    """Persists chunks and performs scope-filtered retrieval operations."""

    async def replace_document_chunks(
        self,
        chunks: Sequence[Chunk],
        embeddings: Sequence[Sequence[float]],
        *,
        embedding_profile: str,
    ) -> None: ...

    async def dense_search(self, query_embedding: Sequence[float], *, session_id: str, profile: str, limit: int) -> list[SearchHit]: ...

    async def bm25_search(self, query: str, *, session_id: str, limit: int) -> list[SearchHit]: ...

    async def delete_document(self, *, session_id: str, file_id: str) -> int: ...

    async def delete_session(self, *, session_id: str) -> int: ...
