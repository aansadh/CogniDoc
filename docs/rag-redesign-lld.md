# RAG redesign: low-level design

**Status:** Approved and implemented on `feature/rag` as a fresh RAG package. The legacy pipeline modules were removed. The separate UI and non-RAG API/session code remain outside this rewrite. Runtime validation is pending.

## Goals

- Replace the current tightly coupled LangChain RAG code with explicit, testable Python components.
- Keep provider and model choice configurable; keep the current E5 embedding profile until evaluation justifies changing it.
- Improve retrieval with dense and lexical candidates, deterministic fusion, and traceable source references.
- Keep each migration step small and compare it with a repeatable baseline.
- Use LangGraph to orchestrate bounded workflow steps, not to introduce an unconstrained autonomous agent loop.
- Use object-oriented design where it improves ownership and lifecycle clarity; do not wrap pure algorithms in stateful classes without a reason.
- Run infrastructure services in Docker containers; do not depend on host-installed databases.

## Proposed package boundaries

```text
Backend/rag/
  domain/
    models.py              # CanonicalDocument, Chunk, SearchHit, Citation
    ports.py               # Protocols for embedder, vector index, lexical index, generator
  ingestion/
    adapters/              # PDF and web adapters initially; future adapters by format
    normalize.py           # Normalize extracted blocks and preserve source spans
    chunking.py            # Structure-aware chunking with stable chunk identifiers
  retrieval/
    dense.py               # Vector database adapter and dense query
    lexical.py             # BM25 index build/update/query
    fusion.py              # Reciprocal-rank fusion
    context.py             # Deduplicate and select evidence under a token budget
  generation/
    providers.py           # Direct provider clients behind a small application interface
    schemas.py             # Validated answer and citation output
  graph/
    state.py               # Typed graph input/output and internal state
    nodes.py               # Small synchronous/async node functions
    workflow.py            # LangGraph topology and bounded conditional paths
```

This is a new package, not a refactor that keeps `pipeline.py` or `vectorstore_repository.py` as internal layers. The old pipeline, Chroma repository, LangChain embedding wrapper, and imports were removed; `rag/` is now the new module root.

Names and exact package layout are proposals; they can be simplified to match the codebase conventions during implementation.

Use classes for stateful services, repositories, provider adapters, and graph workflow construction where they clarify lifecycle and dependencies. Use typed data objects for domain values. Keep deterministic operations such as reciprocal-rank fusion, metric calculations, and pure text transformations as small functions when that makes them easier to test.

## Core contracts

- **Canonical document:** document ID, source URI/name, source type, ingestion time, and ordered content blocks. Each block carries text, heading path, and source locator such as PDF page or webpage URL/anchor.
- **Chunk:** stable chunk ID, parent/section ID, text, source locator, and metadata. Never use mutable list position as the only identity.
- **Search hit:** chunk ID, channel (`dense` or `bm25`), original channel rank/score, and chunk payload.
- **Answer:** response text, citations referencing retrieved chunk IDs, and an abstention/insufficient-evidence state.
- **Model provider:** application code calls a small local protocol. Provider-specific SDK objects do not leak into graph state or retrieval modules.

Version the embedding model, dimensionality, and text preprocessing as an index profile. An embedding-profile change creates/rebuilds an index; it must not silently mix vectors from different profiles.

## Query graph

```text
START
  -> validate_request_and_scope
  -> prepare_query
  -> retrieve_dense  ─┐
  -> retrieve_bm25   ─┴ (parallel where supported)
  -> fuse_rrf
  -> optional_parent_expansion
  -> optional_rerank
  -> select_context_with_token_budget
  -> rehydrate_context_within_model_budget
  -> generate_structured_answer
  -> validate_citations_and_grounding
       ├─ valid / insufficient evidence -> END
       └─ invalid citations -> one bounded repair attempt -> END
```

Session authorization and scope filtering must be applied before returning candidates from either retrieval channel. Candidate text is fetched for reranking; the graph carries only the bounded candidate set into context selection. Each retrieval/generation node records timing or candidate counts. A query rewrite or HyDE branch is deferred until evaluation shows a specific retrieval failure it can address.

The request may carry bounded prior turns; otherwise recent turns are rehydrated from PostgreSQL for that session. A context manager reserves room for system instructions and output, keeps evidence for the current question first, then fits the newest history within the configured budget. Older turns are dropped; automatic summarization is not implemented because this would add a generation call and lossy memory to the request path. Provider tokenizers/context sizes are not discoverable for every compatible endpoint, so conservative configured limits and tokenizer estimates are used; provider-reported usage is included when available. The response includes estimated input/output budget and truncation counts.

The answer contract is structured (`answer`, `citations`, `insufficient_evidence`). Validate that every citation refers to a retrieved chunk and that each factual citation is present in selected context. Permit one bounded repair request for malformed/unsupported citations, then abstain safely. Never rely on a prompt alone to enforce output format.

## Retrieval behavior

1. Search PostgreSQL/pgvector for a configurable dense candidate pool.
2. Search a BM25 index over the same chunk IDs and access scope.
3. Fuse the ranked lists with reciprocal-rank fusion; retain channel ranks for diagnosis.
4. Deduplicate by stable chunk ID and optionally expand winning children to nearby parent/section context.
5. Rerank only when enabled and after candidate fusion; do not conflate reranking with fusion.
6. Select context by token budget, preserving citations and source locators.

The implemented target is a PostgreSQL-backed RAG index using `pgvector` for dense retrieval and `pg_textsearch` for BM25, so chunk text, metadata, embeddings, and both retrieval indexes share one store. Index update/delete behavior is session/file scoped. Live database and migration validation remains pending.

## Infrastructure and vector-store decision

All supporting infrastructure used for development or evaluation must run in Docker. `Backend/compose.yaml` defines Dockerized MongoDB and PostgreSQL services. The application RAG path now uses PostgreSQL; Chroma is not maintained in parallel.

| Option | Advantages for CogniDoc | Costs and risks |
| --- | --- | --- |
| Chroma | Simple vector-store API; quick local setup; metadata filtering; supports running a Chroma server in Docker. Keeps the existing implementation easy to baseline. | BM25 needs another index/implementation; chunk data and vectors remain separate from Mongo metadata; a second retrieval store must be kept in sync. |
| PostgreSQL + `pgvector` + `pg_textsearch` | One RAG store for chunk text, metadata, dense vectors, and BM25 indexes; SQL transactions and joins help keep chunk/index updates consistent; uses Docker; `pgvector` supports exact and approximate vector search. `pg_textsearch` provides BM25 and is PostgreSQL-licensed. | Requires SQL schema/migrations and PostgreSQL operations; `pg_textsearch` requires a PostgreSQL 17/18 image with the extension installed and preloaded; HNSW filtering needs tuning because approximate search may scan candidates before applying metadata filters. MongoDB remains for session/file metadata unless a later migration is approved. |

**Decision:** use PostgreSQL with `pgvector` and `pg_textsearch` as the only RAG index, while retaining MongoDB for existing account/session/file records. No Chroma index is maintained in parallel. A populated index is tied to one active embedding profile; model/profile changes require re-embedding before use.

PostgreSQL's built-in full-text search is a simpler alternative, but it ranks with `ts_rank`/`ts_rank_cd`, not BM25. `pg_textsearch` is preferred for the stated BM25 requirement; pin the supported PostgreSQL/extension versions in the Docker image and review extension compatibility when upgrading.

## LangChain removal boundary

Remove direct application use of LangChain chains, document classes, splitters, embeddings wrappers, vector-store wrappers, retrievers, and loaders. Use standard Python dataclasses/Pydantic models, direct PostgreSQL clients for persistence and retrieval, direct embedding/provider clients, and explicit algorithms.

There is a packaging constraint: the current LangGraph Python package declares `langchain-core` as a dependency. Per approval, remove **all LangChain APIs and abstractions from CogniDoc application code**, while accepting `langchain-core` only as LangGraph's transitive dependency. Do not add it directly as an application integration.

## Evaluation design and baseline status

The historical five-question PostgreSQL dense/BM25 experiment is recorded in `docs/run-log.md`; it predates the new chunker and query path and is not a baseline for this implementation. The user canceled the in-progress new evaluation-harness task and redirected the branch to a fresh full pipeline rewrite. No evaluation data or index is shared with application user data. Do not present the historical numbers as current pipeline quality or latency.

## Incremental sequence

1. Add application-owned domain contracts, source adapters, chunking, direct embedding providers, and PostgreSQL lifecycle/schema.
2. Add dense and BM25 repositories, RRF, optional reranking, and token-budgeted context selection.
3. Add LangGraph orchestration, session history rehydration, model provider, structured answer and citation validation.
4. Wire ingestion/query/delete routes to the new services and remove legacy Chroma/LangChain application modules.
5. Validate the Docker migration, API compatibility, and retrieval/generation flow; record any measurements before tuning quality or performance.

