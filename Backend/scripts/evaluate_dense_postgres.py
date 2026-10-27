"""Build an isolated PostgreSQL index and compare dense, BM25, and fused retrieval.

Run from Backend in Docker, for example:
    docker compose --profile evaluation run --rm rag-eval python -m scripts.evaluate_dense_postgres --list-chunks
    docker compose --profile evaluation run --rm rag-eval python -m scripts.evaluate_dense_postgres --dataset tests/data/rag_web_eval.json
"""

import argparse
import hashlib
import json
import math
import statistics
import time
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from evaluation.metrics import retrieval_metrics
from rag.domain.models import CanonicalDocument
from rag.embeddings.providers import SentenceTransformerEmbedder
from rag.ingestion.adapters.text import PlainTextAdapter
from rag.ingestion.adapters.web import WebPageAdapter
from rag.ingestion.chunking import StructureAwareChunker
from web_extraction.web_scraper import WebScraper

SOURCE_URL = "https://docs.langchain.com/langsmith/evaluate-rag-tutorial"
EMBEDDING_MODEL_NAME = "intfloat/e5-small-v2"
VECTOR_DIMENSIONS = 384
TABLE_NAME = "rag_eval_chunks"
BM25_INDEX_NAME = "rag_eval_chunks_content_bm25_idx"
RRF_CONSTANT = 60
HYBRID_CANDIDATE_K = 20


def _chunk_reference(index: int, text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return f"tutorial:{index:04d}:{digest}"


def _load_source_chunks() -> tuple[str, str, list[dict]]:
    scraper = WebScraper(SOURCE_URL)
    content = scraper.scrape()
    if not content.strip():
        raise RuntimeError(f"The scraper returned no content for {SOURCE_URL}")

    source_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    blocks = WebPageAdapter._extract_blocks(scraper.html_content or "", SOURCE_URL)
    if not blocks:
        blocks = list(PlainTextAdapter().load(content, document_id="tutorial", source_name="tutorial").blocks)
    document = CanonicalDocument(
        document_id="tutorial",
        source_name="tutorial",
        source_uri=SOURCE_URL,
        source_type="web",
        blocks=tuple(blocks),
    )
    chunks = StructureAwareChunker(max_chars=1000, overlap_chars=100).chunk(
        document,
        session_id="evaluation",
        file_id="tutorial",
    )
    records = [
        {
            "chunk_id": _chunk_reference(index, chunk.text),
            "chunk_index": index,
            "content": chunk.text,
        }
        for index, chunk in enumerate(chunks)
    ]
    return content, source_digest, records


def _load_dataset(path: Path, source_digest: str) -> list[dict]:
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if dataset.get("source_url") != SOURCE_URL:
        raise ValueError("The dataset source_url must match the configured tutorial URL.")
    if dataset.get("source_sha256") != source_digest:
        raise ValueError("The scraped source changed; review and relabel the gold chunk IDs.")

    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("The dataset must contain a non-empty cases array.")
    for index, case in enumerate(cases):
        if not case.get("id") or not case.get("query"):
            raise ValueError(f"Dataset case {index} requires id and query fields.")
        if not isinstance(case.get("relevant_chunk_ids"), list) or not case["relevant_chunk_ids"]:
            raise ValueError(f"Dataset case {index} requires relevant_chunk_ids.")
    return cases


def _prepare_index(records: list[dict], database_url: str) -> None:
    embedding_model = SentenceTransformerEmbedder(EMBEDDING_MODEL_NAME)
    embeddings = embedding_model.embed_documents([record["content"] for record in records])

    with psycopg.connect(database_url) as connection:
        register_vector(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                f"""CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    chunk_id TEXT PRIMARY KEY,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding VECTOR({VECTOR_DIMENSIONS}) NOT NULL
                )"""
            )
            cursor.execute(f"DROP INDEX IF EXISTS {BM25_INDEX_NAME}")
            cursor.execute(f"TRUNCATE TABLE {TABLE_NAME}")
            cursor.executemany(
                f"""INSERT INTO {TABLE_NAME} (chunk_id, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s)""",
                [
                    (record["chunk_id"], record["chunk_index"], record["content"], embedding)
                    for record, embedding in zip(records, embeddings)
                ],
            )
            cursor.execute(
                f"""CREATE INDEX {BM25_INDEX_NAME} ON {TABLE_NAME}
                    USING bm25(content) WITH (text_config='english')"""
            )


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    position = max(0, math.ceil(quantile * len(ordered)) - 1)
    return ordered[position]


def _reciprocal_rank_fusion(*ranked_lists: list[str], limit: int) -> list[str]:
    scores: dict[str, float] = {}
    for ranked_list in ranked_lists:
        for rank, chunk_id in enumerate(ranked_list, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_CONSTANT + rank)
    return sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:limit]


def _score_rankings(ranked_results: list[list[str]], relevant_results: list[set[str]], k: int) -> dict:
    return retrieval_metrics(ranked_results, relevant_results, k)


def evaluate(dataset_path: Path, database_url: str, k: int, source_digest: str, records: list[dict]) -> dict:
    cases = _load_dataset(dataset_path, source_digest)
    available_chunk_ids = {record["chunk_id"] for record in records}
    stale_labels = sorted({
        chunk_id
        for case in cases
        for chunk_id in case["relevant_chunk_ids"]
        if chunk_id not in available_chunk_ids
    })
    if stale_labels:
        raise ValueError(
            "The gold labels refer to chunks from a previous chunking strategy. "
            "Use --list-chunks and relabel before evaluating this pipeline."
        )
    known_chunk_ids = {record["chunk_id"] for record in records}
    for case in cases:
        missing_ids = set(case["relevant_chunk_ids"]) - known_chunk_ids
        if missing_ids:
            raise ValueError(f"Case {case['id']} contains unknown gold chunks: {sorted(missing_ids)}")

    embedding_model = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)
    relevant_results = []
    ranked_by_mode = {"dense": [], "bm25": [], "hybrid_rrf": []}
    latencies_by_mode = {"dense": [], "bm25": [], "hybrid_rrf": []}
    per_query = []
    candidate_k = max(k, HYBRID_CANDIDATE_K)

    with psycopg.connect(database_url) as connection:
        register_vector(connection)
        with connection.cursor() as cursor:
            for case in cases:
                dense_started_at = time.perf_counter()
                query_embedding = embedding_model.embed_query(case["query"])
                embedding_latency_ms = (time.perf_counter() - dense_started_at) * 1000
                cursor.execute(
                    f"""SELECT chunk_id FROM {TABLE_NAME}
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s""",
                    (query_embedding, k),
                )
                dense_top_k = [row[0] for row in cursor.fetchall()]
                dense_latency_ms = (time.perf_counter() - dense_started_at) * 1000

                hybrid_dense_started_at = time.perf_counter()
                cursor.execute(
                    f"""SELECT chunk_id FROM {TABLE_NAME}
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s""",
                    (query_embedding, candidate_k),
                )
                dense_candidates = [row[0] for row in cursor.fetchall()]
                hybrid_dense_latency_ms = (time.perf_counter() - hybrid_dense_started_at) * 1000

                bm25_started_at = time.perf_counter()
                cursor.execute(
                    f"""SELECT chunk_id FROM {TABLE_NAME}
                        ORDER BY content <@> to_bm25query(%s, '{BM25_INDEX_NAME}')
                        LIMIT %s""",
                    (case["query"], candidate_k),
                )
                bm25_candidates = [row[0] for row in cursor.fetchall()]
                bm25_latency_ms = (time.perf_counter() - bm25_started_at) * 1000

                ranked_modes = {
                    "dense": dense_top_k,
                    "bm25": bm25_candidates[:k],
                    "hybrid_rrf": _reciprocal_rank_fusion(
                        dense_candidates,
                        bm25_candidates,
                        limit=k,
                    ),
                }
                hybrid_latency_ms = embedding_latency_ms + hybrid_dense_latency_ms + bm25_latency_ms
                mode_latencies = {
                    "dense": dense_latency_ms,
                    "bm25": bm25_latency_ms,
                    "hybrid_rrf": hybrid_latency_ms,
                }

                relevant_results.append(set(case["relevant_chunk_ids"]))
                for mode in ranked_by_mode:
                    ranked_by_mode[mode].append(ranked_modes[mode])
                    latencies_by_mode[mode].append(mode_latencies[mode])
                per_query.append({
                    "id": case["id"],
                    "retrieval_modes": {
                        mode: {
                            "latency_ms": round(mode_latencies[mode], 2),
                            "ranked_chunk_ids": ranked_modes[mode],
                        }
                        for mode in ranked_modes
                    },
                    "relevant_chunk_ids": case["relevant_chunk_ids"],
                })

    latency_summary = {
        mode: {
            "mean": round(statistics.mean(values), 2),
            "p50": round(_percentile(values, 0.50), 2),
            "p95": round(_percentile(values, 0.95), 2),
        }
        for mode, values in latencies_by_mode.items()
    }

    return {
        "retrieval_modes": ["dense", "bm25", "hybrid_rrf"],
        "source_url": SOURCE_URL,
        "source_sha256": source_digest,
        "embedding_model": EMBEDDING_MODEL_NAME,
        "chunk_count": len(records),
        "query_count": len(cases),
        "k": k,
        "hybrid_candidate_k": candidate_k,
        "rrf_constant": RRF_CONSTANT,
        "metrics_by_mode": {
            mode: _score_rankings(ranked, relevant_results, k)
            for mode, ranked in ranked_by_mode.items()
        },
        "latency_ms_by_mode": latency_summary,
        "queries": per_query,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--database-url", default="postgresql://cognidoc:cognidoc-local-only@postgres:5432/cognidoc")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--list-chunks", action="store_true", help="Print chunk IDs and short previews for gold labeling.")
    args = parser.parse_args()
    if not args.list_chunks and args.dataset is None:
        parser.error("--dataset is required unless --list-chunks is used")
    if args.k < 1:
        parser.error("--k must be at least 1")
    return args


def main() -> None:
    args = parse_args()
    _, source_digest, records = _load_source_chunks()
    if args.list_chunks:
        print(json.dumps({
            "source_url": SOURCE_URL,
            "source_sha256": source_digest,
            "chunk_count": len(records),
            "chunks": [
                {"chunk_id": record["chunk_id"], "chunk_index": record["chunk_index"], "preview": record["content"][:180]}
                for record in records
            ],
        }, indent=2, ensure_ascii=False))
        return

    database_url = args.database_url
    import os
    database_url = os.getenv("RAG_EVAL_DATABASE_URL", database_url)
    _prepare_index(records, database_url)
    report = evaluate(args.dataset, database_url, args.k, source_digest, records)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
