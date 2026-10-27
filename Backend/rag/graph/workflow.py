"""Bounded, observable LangGraph flow for evidence-grounded question answering."""
import asyncio
from dataclasses import replace
import logging
import time

from langgraph.graph import END, START, StateGraph

from rag.domain.models import QueryRequest
from rag.generation.answer import GroundedAnswerGenerator
from rag.graph.state import RagState
from rag.retrieval.fusion import reciprocal_rank_fusion
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.reranker import CrossEncoderReranker

logger = logging.getLogger(__name__)


class RagQueryWorkflow:
    """Builds a bounded graph with separate dense, lexical, fusion and answer nodes."""

    def __init__(
        self,
        retriever: HybridRetriever,
        answer_generator: GroundedAnswerGenerator,
        reranker: CrossEncoderReranker | None,
        *,
        candidate_k: int,
        final_k: int,
    ):
        self._retriever = retriever
        self._answer_generator = answer_generator
        self._reranker = reranker
        self._candidate_k = candidate_k
        self._final_k = final_k
        self._graph = self._build().compile()

    async def answer(self, request: QueryRequest):
        result = await self._graph.ainvoke({"request": request, "timings_ms": {}})
        return result["answer"]

    def _build(self):
        graph = StateGraph(RagState)
        graph.add_node("prepare_query", self._prepare_query)
        graph.add_node("retrieve_dense", self._retrieve_dense)
        graph.add_node("retrieve_bm25", self._retrieve_bm25)
        graph.add_node("fuse_rankings", self._fuse_rankings)
        graph.add_node("rerank_candidates", self._rerank_candidates)
        graph.add_node("select_context", self._select_context)
        graph.add_node("generate_validated_answer", self._generate_answer)

        graph.add_edge(START, "prepare_query")
        graph.add_edge("prepare_query", "retrieve_dense")
        graph.add_edge("prepare_query", "retrieve_bm25")
        graph.add_edge(["retrieve_dense", "retrieve_bm25"], "fuse_rankings")
        graph.add_edge("fuse_rankings", "rerank_candidates")
        graph.add_edge("rerank_candidates", "select_context")
        graph.add_edge("select_context", "generate_validated_answer")
        graph.add_edge("generate_validated_answer", END)
        return graph

    async def _prepare_query(self, state: RagState) -> dict:
        request: QueryRequest = state["request"]
        if not request.query.strip() or not request.session_id:
            raise ValueError("A non-empty query and session scope are required")
        started = time.perf_counter()
        embedding = await self._retriever.embed_query(request.query)
        timings = dict(state.get("timings_ms", {}))
        timings["query_embedding"] = round((time.perf_counter() - started) * 1000, 2)
        return {"query_embedding": embedding, "timings_ms": timings}

    async def _retrieve_dense(self, state: RagState) -> dict:
        request = state["request"]
        started = time.perf_counter()
        hits = await self._retriever.search_dense(
            state["query_embedding"],
            session_id=request.session_id,
        )
        return {
            "dense_hits": hits,
            "dense_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    async def _retrieve_bm25(self, state: RagState) -> dict:
        request = state["request"]
        started = time.perf_counter()
        hits = await self._retriever.search_bm25(request.query, session_id=request.session_id)
        return {
            "bm25_hits": hits,
            "bm25_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    async def _fuse_rankings(self, state: RagState) -> dict:
        started = time.perf_counter()
        candidates = reciprocal_rank_fusion(
            (state.get("dense_hits", []), state.get("bm25_hits", [])),
            constant=self._retriever.rrf_constant,
            limit=self._candidate_k,
        )
        timings = dict(state.get("timings_ms", {}))
        timings.update({
            "dense_search": state.get("dense_elapsed_ms", 0.0),
            "bm25_search": state.get("bm25_elapsed_ms", 0.0),
            "rrf_fusion": round((time.perf_counter() - started) * 1000, 2),
        })
        return {
            "fused_candidates": candidates,
            "retrieval_candidate_count": len(candidates),
            "timings_ms": timings,
        }

    async def _rerank_candidates(self, state: RagState) -> dict:
        request: QueryRequest = state["request"]
        candidates = state.get("fused_candidates", [])
        started = time.perf_counter()
        if self._reranker and candidates:
            try:
                candidates = await asyncio.to_thread(
                    self._reranker.rerank,
                    request.query,
                    candidates,
                    limit=self._final_k,
                )
            except Exception:
                logger.exception("Reranking failed; using RRF order for this request")
                candidates = candidates[:self._final_k]
        else:
            candidates = candidates[:self._final_k]
        timings = dict(state.get("timings_ms", {}))
        timings["reranking"] = round((time.perf_counter() - started) * 1000, 2)
        return {"candidates": candidates, "timings_ms": timings}

    async def _select_context(self, state: RagState) -> dict:
        request: QueryRequest = state["request"]
        selected = self._answer_generator.select_context(request, state.get("candidates", []))
        return {"selected_context": selected}

    async def _generate_answer(self, state: RagState) -> dict:
        started = time.perf_counter()
        answer = await self._answer_generator.answer_selected(
            state["request"],
            state["selected_context"],
        )
        timings = dict(state.get("timings_ms", {}))
        timings["generation_and_citation_validation"] = round((time.perf_counter() - started) * 1000, 2)
        answer = replace(answer, trace={
            **answer.trace,
            "retrieval_candidate_count": state.get("retrieval_candidate_count", 0),
            "selected_chunk_count": len(state.get("candidates", [])),
            "timings_ms": timings,
        })
        return {"answer": answer, "timings_ms": timings}
