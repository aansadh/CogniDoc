from functools import lru_cache
from collections.abc import Sequence

from rag.domain.models import SearchHit


@lru_cache(maxsize=2)
def _load_cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


class CrossEncoderReranker:
    """Reranks a bounded hybrid candidate set with a configurable local model."""

    def __init__(self, model_name: str, batch_size: int = 16):
        self.model_name = model_name
        self.batch_size = batch_size

    def rerank(self, query: str, candidates: Sequence[SearchHit], *, limit: int) -> list[SearchHit]:
        if not candidates:
            return []
        model = _load_cross_encoder(self.model_name)
        pairs = [(query, hit.chunk.text) for hit in candidates]
        scores = model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
        ordered = sorted(zip(candidates, scores), key=lambda pair: (-float(pair[1]), pair[0].chunk.chunk_id))[:limit]
        return [
            SearchHit(
                chunk=hit.chunk,
                channel="reranked",
                rank=index,
                score=float(score),
                channel_ranks=hit.channel_ranks,
            )
            for index, (hit, score) in enumerate(ordered, start=1)
        ]
