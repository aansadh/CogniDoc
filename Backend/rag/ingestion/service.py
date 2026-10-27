import asyncio
from collections.abc import Sequence

from rag.domain.models import CanonicalDocument, Chunk
from rag.domain.ports import ChunkRepository, Embedder
from rag.ingestion.adapters.registry import SourceAdapterRegistry
from rag.ingestion.chunking import StructureAwareChunker


class IngestionService:
    """Coordinates source extraction, canonical chunking, embedding, and indexing."""

    def __init__(
        self,
        adapters: SourceAdapterRegistry,
        chunker: StructureAwareChunker,
        embedder: Embedder,
        repository: ChunkRepository,
        conversation_repository=None,
    ):
        self._adapters = adapters
        self._chunker = chunker
        self._embedder = embedder
        self._repository = repository
        self._conversation_repository = conversation_repository

    async def ingest(
        self,
        source_type: str,
        source: str | bytes,
        *,
        document_id: str,
        file_id: str,
        session_id: str,
        source_name: str,
    ) -> int:
        adapter = self._adapters.get(source_type)
        document: CanonicalDocument = await asyncio.to_thread(
            adapter.load,
            source,
            document_id=document_id,
            source_name=source_name,
        )
        chunks = self._chunker.chunk(document, session_id=session_id, file_id=file_id)
        if not chunks:
            raise ValueError(f"Source {source_name!r} did not contain indexable text")
        embeddings = await asyncio.to_thread(self._embedder.embed_documents, [chunk.text for chunk in chunks])
        self._validate_embeddings(chunks, embeddings)
        await self._repository.replace_document_chunks(
            chunks,
            embeddings,
            embedding_profile=self._embedder.profile,
        )
        return len(chunks)

    async def delete_document(self, *, session_id: str, file_id: str) -> int:
        return await self._repository.delete_document(session_id=session_id, file_id=file_id)

    async def delete_session(self, *, session_id: str) -> int:
        deleted = await self._repository.delete_session(session_id=session_id)
        if self._conversation_repository is not None:
            await self._conversation_repository.delete_session(session_id)
        return deleted

    def _validate_embeddings(self, chunks: Sequence[Chunk], embeddings: Sequence[Sequence[float]]) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Embedding provider returned a different number of vectors than chunks")
        expected_dimension = self._embedder.dimension
        if any(len(vector) != expected_dimension for vector in embeddings):
            raise ValueError(f"Embedding provider must return vectors of dimension {expected_dimension}")
