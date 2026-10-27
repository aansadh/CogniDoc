from typing import Any, TypedDict

from rag.domain.models import Answer, QueryRequest, SearchHit
from rag.retrieval.context import SelectedContext


class RagState(TypedDict, total=False):
    request: QueryRequest
    query_embedding: list[float]
    dense_hits: list[SearchHit]
    bm25_hits: list[SearchHit]
    dense_elapsed_ms: float
    bm25_elapsed_ms: float
    fused_candidates: list[SearchHit]
    retrieval_candidate_count: int
    candidates: list[SearchHit]
    selected_context: SelectedContext
    answer: Answer
    timings_ms: dict[str, float]
    errors: list[str]
    trace: dict[str, Any]
