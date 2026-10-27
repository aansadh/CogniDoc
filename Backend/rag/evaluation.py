"""Pure retrieval evaluation metrics for local RAG benchmarks."""

from math import log2
from typing import Hashable, Iterable, Sequence


def retrieval_metrics(
    ranked_results: Sequence[Sequence[Hashable]],
    relevant_results: Sequence[Iterable[Hashable]],
    k: int,
) -> dict[str, float]:
    """Calculate macro-averaged retrieval metrics for a set of queries.

    Result identifiers should be stable and comparable between retrieved and
    relevant items. For the current Chroma index, source page references are a
    practical identifier until stable chunk IDs are available in every record.
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    if len(ranked_results) != len(relevant_results):
        raise ValueError("ranked_results and relevant_results must have equal length")
    if not ranked_results:
        raise ValueError("at least one query result is required")

    hit_rates = []
    recalls = []
    precisions = []
    reciprocal_ranks = []
    ndcgs = []

    for ranked, relevant_items in zip(ranked_results, relevant_results):
        relevant = set(relevant_items)
        if not relevant:
            raise ValueError("each query must have at least one relevant result")

        top_results = list(ranked[:k])
        relevant_hits = [item for item in top_results if item in relevant]
        hit_rates.append(float(bool(relevant_hits)))
        recalls.append(len(set(relevant_hits)) / len(relevant))
        precisions.append(len(relevant_hits) / k)

        first_relevant_rank = next(
            (rank for rank, item in enumerate(top_results, start=1) if item in relevant),
            None,
        )
        reciprocal_ranks.append(
            1.0 / first_relevant_rank if first_relevant_rank is not None else 0.0
        )

        dcg = sum(
            1.0 / log2(rank + 1)
            for rank, item in enumerate(top_results, start=1)
            if item in relevant
        )
        ideal_relevant_count = min(len(relevant), k)
        ideal_dcg = sum(1.0 / log2(rank + 1) for rank in range(1, ideal_relevant_count + 1))
        ndcgs.append(dcg / ideal_dcg if ideal_dcg else 0.0)

    query_count = len(ranked_results)
    return {
        f"hit_rate@{k}": sum(hit_rates) / query_count,
        f"recall@{k}": sum(recalls) / query_count,
        f"precision@{k}": sum(precisions) / query_count,
        f"mrr@{k}": sum(reciprocal_ranks) / query_count,
        f"ndcg@{k}": sum(ndcgs) / query_count,
    }
