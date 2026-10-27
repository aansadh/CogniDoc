"""Evaluate current local Chroma retrieval against a labeled JSON dataset.

Run from Backend with:
    python -m scripts.evaluate_retrieval --dataset path/to/questions.json
"""

import argparse
import json
import math
import statistics
import time
from pathlib import Path
from typing import Optional

from langchain_chroma import Chroma

from rag.embeddings.embeddings_store import get_embedding_model
from rag.evaluation import retrieval_metrics


def source_page_reference(metadata: dict) -> Optional[str]:
    """Build a stable page-level reference from Chroma metadata."""
    source_id = metadata.get("file_id") or metadata.get("file_name")
    page = metadata.get("page")
    if source_id is None or page is None:
        return None
    return f"{source_id}:{page}"


def percentile(values: list[float], percentile_value: float) -> float:
    ordered = sorted(values)
    position = max(0, math.ceil(percentile_value * len(ordered)) - 1)
    return ordered[position]


def load_dataset(dataset_path: Path) -> list[dict]:
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("The evaluation dataset must be a non-empty JSON array.")

    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"Dataset entry {index} must be a JSON object.")
        if not case.get("id") or not case.get("query"):
            raise ValueError(f"Dataset entry {index} must include non-empty id and query fields.")
        if not isinstance(case.get("relevant_pages"), list) or not case["relevant_pages"]:
            raise ValueError(f"Dataset entry {index} must include relevant_pages.")

    return cases


def evaluate(args: argparse.Namespace) -> dict:
    cases = load_dataset(args.dataset)
    embedding_model = get_embedding_model("huggingface", args.embedding_model)
    vectorstore = Chroma(
        persist_directory=str(args.index_path),
        embedding_function=embedding_model,
    )

    ranked_results = []
    relevant_results = []
    query_latencies = []
    per_query = []

    for case in cases:
        started_at = time.perf_counter()
        documents = vectorstore.similarity_search(
            case["query"],
            k=args.k,
            filter=case.get("filter"),
        )
        latency_ms = (time.perf_counter() - started_at) * 1000
        query_latencies.append(latency_ms)

        ranked_references = []
        for document in documents:
            reference = source_page_reference(document.metadata)
            if reference is not None and reference not in ranked_references:
                ranked_references.append(reference)

        relevant_references = {
            f"{page['file_id']}:{page['page']}"
            for page in case["relevant_pages"]
        }
        ranked_results.append(ranked_references)
        relevant_results.append(relevant_references)
        per_query.append({
            "id": case["id"],
            "latency_ms": round(latency_ms, 2),
            "ranked_pages": ranked_references,
            "relevant_pages": sorted(relevant_references),
        })

    return {
        "retrieval_mode": "dense",
        "embedding_model": args.embedding_model,
        "index_path": str(args.index_path),
        "k": args.k,
        "query_count": len(cases),
        "metrics": retrieval_metrics(ranked_results, relevant_results, args.k),
        "latency_ms": {
            "mean": round(statistics.mean(query_latencies), 2),
            "p50": round(percentile(query_latencies, 0.50), 2),
            "p95": round(percentile(query_latencies, 0.95), 2),
        },
        "queries": per_query,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--index-path", type=Path, default=Path("chroma_db"))
    parser.add_argument("--embedding-model", default="intfloat/e5-small-v2")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")
    return args


def main() -> None:
    args = parse_args()
    report = evaluate(args)
    serialized_report = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(serialized_report + "\n", encoding="utf-8")
    print(serialized_report)


if __name__ == "__main__":
    main()
