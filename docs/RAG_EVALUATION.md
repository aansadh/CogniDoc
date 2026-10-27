# Local RAG Evaluation

## Purpose

This evaluation harness establishes a repeatable retrieval baseline before changing retrieval behavior. It uses the local Chroma index and a local Hugging Face embedding model. It does not call an LLM or any hosted API.

## Labeled dataset format

Create a JSON array outside version control when it contains private document names or IDs. Each question should identify the source pages that contain evidence for its answer:

```json
[
  {
    "id": "policy-effective-date",
    "query": "When did the revised policy take effect?",
    "filter": {"session_id": "the-indexed-session-id"},
    "relevant_pages": [
      {"file_id": "the-indexed-file-id", "page": 2}
    ]
  }
]
```

The page value must match the metadata stored in Chroma (PyMuPDF page indexes are commonly zero-based). Use at least one relevant page for each question. Include answerable and no-answer questions in the wider answer-quality dataset; retrieval metrics in this first script require a relevant page, so no-answer cases need a separate abstention evaluation later.

Do not commit private source IDs or document text. A future improvement can use stable chunk IDs, but the existing collection may not have chunk indexes on every record. This first baseline therefore measures whether the correct source page appears in the ranked results.

## Run the metric tests

From `Backend`:

```bash
python -m unittest discover -s tests -v
```

The tests verify metric calculations only. They are not a quality score for the current retriever.

## Run the dense-retrieval baseline

From `Backend`, after creating the labeled JSON file and ensuring the Chroma index exists:

```bash
python -m scripts.evaluate_retrieval \
  --dataset /path/to/local/retrieval-questions.json \
  --index-path chroma_db \
  --embedding-model intfloat/e5-small-v2 \
  --k 5 \
  --output /path/to/local/dense-baseline.json
```

The command reports hit rate, recall, precision, MRR, nDCG, and mean/p50/p95 query latency. It also records the ranked page references per question so missed evidence can be inspected.

The local embedding model may be downloaded the first time the script runs; after that, inference can run from the local cache. The script uses the current raw-text E5 embedding behavior to match the existing index. Do not add E5 query/document prefixes to this benchmark until the index has been rebuilt with matching document prefixes.

## Comparing retrieval changes

Keep the same index snapshot, questions, page labels, embedding profile, and hardware when comparing runs. Save each report outside the repository or in a controlled results location. Change one factor at a time: candidate count, dense/keyword fusion, RRF weighting, parent context, reranker, then query rewriting. Record both relevance metrics and latency; higher retrieval scores alone do not justify a large latency increase.

The labeled set should include exact IDs/names, paraphrases, multi-page answers, table questions, and questions from documents with similar topics. Add no-answer questions to answer evaluation to measure whether the complete system abstains correctly.
