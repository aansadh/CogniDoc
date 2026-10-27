import asyncio
from collections.abc import Sequence

from rag.domain.ports import ChunkRepository, Embedder
from rag.domain.models import SearchHit
from rag.retrieval.fusion import reciprocal_rank_fusion


class HybridRetriever:
    """Runs dense and BM25 searches concurrently, then fuses their rankings."""

    def __init__(
        self,
        repository: ChunkRepository,
        embedder: Embedder,
        *,
        dense_candidate_k: int = 20,
        bm25_candidate_k: int = 20,
        rrf_constant: int = 60,
    ):
        self._repository = repository
        self._embedder = embedder
        self._dense_candidate_k = dense_candidate_k
        self._bm25_candidate_k = bm25_candidate_k
        self._rrf_constant = rrf_constant

    @property
    def rrf_constant(self) -> int:
        return self._rrf_constant

    async def retrieve(self, query: str, *, session_id: str, limit: int = 5) -> list[SearchHit]:
        if limit < 1:
            raise ValueError("Result limit must be positive")
        query_embedding = await self.embed_query(query)
        dense_hits, lexical_hits = await asyncio.gather(
            self.search_dense(query_embedding, session_id=session_id),
            self.search_bm25(query, session_id=session_id),
        )
        return reciprocal_rank_fusion(
            (dense_hits, lexical_hits),
            constant=self._rrf_constant,
            limit=limit,
        )

    async def embed_query(self, query: str) -> list[float]:
        return await asyncio.to_thread(self._embedder.embed_query, query)

    async def search_dense(self, query_embedding: Sequence[float], *, session_id: str) -> list[SearchHit]:
        return await self._repository.dense_search(
            query_embedding,
            session_id=session_id,
            profile=self._embedder.profile,
            limit=self._dense_candidate_k,
        )

    async def search_bm25(self, query: str, *, session_id: str) -> list[SearchHit]:
        return await self._repository.bm25_search(
            query,
            session_id=session_id,
            limit=self._bm25_candidate_k,
        )
