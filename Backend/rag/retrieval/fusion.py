from collections.abc import Sequence

from rag.domain.models import SearchHit


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[SearchHit]],
    *,
    constant: int = 60,
    limit: int | None = None,
) -> list[SearchHit]:
    """Fuse ranked result lists without mixing incomparable raw scores."""
    if constant < 0:
        raise ValueError("RRF constant cannot be negative")
    scores: dict[str, float] = {}
    chunks = {}
    channel_ranks: dict[str, dict[str, int]] = {}
    for ranking in rankings:
        for hit in ranking:
            chunk_id = hit.chunk.chunk_id
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (constant + hit.rank)
            chunks[chunk_id] = hit.chunk
            channel_ranks.setdefault(chunk_id, {})[hit.channel] = hit.rank
    fused = [
        SearchHit(
            chunk=chunks[chunk_id],
            channel="fused",
            rank=0,
            score=score,
            channel_ranks=channel_ranks[chunk_id],
        )
        for chunk_id, score in scores.items()
    ]
    fused.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
    ranked = [
        SearchHit(hit.chunk, hit.channel, index, hit.score, hit.channel_ranks)
        for index, hit in enumerate(fused[:limit], start=1)
    ]
    return ranked
