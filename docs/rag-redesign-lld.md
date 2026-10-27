# RAG redesign: proposed low-level design

**Status:** Approved as the direction on 2026-10-27, with the follow-up constraints recorded below. No BM25 or LangGraph implementation is included in the accompanying documentation change.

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
  -> generate_structured_answer
  -> validate_citations_and_grounding
       ├─ valid / insufficient evidence -> END
       └─ invalid citations -> one bounded repair attempt -> END
```

Session authorization and scope filtering must be applied before returning candidates from either retrieval channel. The graph carries IDs and small metadata between nodes; full chunk text is loaded only for context selection. Each node records timing and candidate counts. A query rewrite or HyDE branch is deferred until the baseline shows a specific retrieval failure it can address.

## Retrieval behavior

1. Search the configured vector store for a configurable dense candidate pool.
2. Search a BM25 index over the same chunk IDs and access scope.
3. Fuse the ranked lists with reciprocal-rank fusion; retain channel ranks for diagnosis.
4. Deduplicate by stable chunk ID and optionally expand winning children to nearby parent/section context.
5. Rerank only when enabled and after candidate fusion; do not conflate reranking with fusion.
6. Select context by token budget, preserving citations and source locators.

BM25 is the first retrieval change after the baseline. The recommended target is a PostgreSQL-backed RAG index using `pgvector` for dense retrieval and `pg_textsearch` for BM25, so chunk text, metadata, embeddings, and both retrieval indexes share one transactional store. Index update/delete behavior must follow document/session scope and be tested before enabling hybrid search in the query path.

## Infrastructure and vector-store decision

All supporting infrastructure used for development or evaluation must run in Docker. The current application still uses embedded Chroma persistence and has no Docker Compose setup; containerizing the current baseline is a prerequisite, not a reason to change its retrieval behavior silently.

| Option | Advantages for CogniDoc | Costs and risks |
| --- | --- | --- |
| Chroma | Simple vector-store API; quick local setup; metadata filtering; supports running a Chroma server in Docker. Keeps the existing implementation easy to baseline. | BM25 needs another index/implementation; chunk data and vectors remain separate from Mongo metadata; a second retrieval store must be kept in sync. |
| PostgreSQL + `pgvector` + `pg_textsearch` | One RAG store for chunk text, metadata, dense vectors, and BM25 indexes; SQL transactions and joins help keep chunk/index updates consistent; uses Docker; `pgvector` supports exact and approximate vector search. `pg_textsearch` provides BM25 and is PostgreSQL-licensed. | Requires SQL schema/migrations and PostgreSQL operations; `pg_textsearch` requires a PostgreSQL 17/18 image with the extension installed and preloaded; HNSW filtering needs tuning because approximate search may scan candidates before applying metadata filters. MongoDB remains for session/file metadata unless a later migration is approved. |

**Recommendation:** use PostgreSQL with `pgvector` and `pg_textsearch` as the target RAG index, while retaining MongoDB for existing account/session/file records in this iteration. This best fits the planned hybrid retrieval and avoids synchronizing separate dense and lexical indexes. Keep the initial baseline on the current Chroma behavior. Then migrate dense retrieval to PostgreSQL and verify dense parity before adding BM25; compare BM25+RRF to that PostgreSQL dense baseline. This separates the storage change from the ranking change.

PostgreSQL's built-in full-text search is a simpler alternative, but it ranks with `ts_rank`/`ts_rank_cd`, not BM25. `pg_textsearch` is preferred for the stated BM25 requirement; pin the supported PostgreSQL/extension versions in the Docker image and review extension compatibility when upgrading.

## LangChain removal boundary

Remove direct application use of LangChain chains, document classes, splitters, embeddings wrappers, vector-store wrappers, retrievers, and loaders. Use standard Python dataclasses/Pydantic models, direct Chroma APIs, direct embedding/provider clients, and explicit algorithms.

There is a packaging constraint: the current LangGraph Python package declares `langchain-core` as a dependency. Per approval, remove **all LangChain APIs and abstractions from CogniDoc application code**, while accepting `langchain-core` only as LangGraph's transitive dependency. Do not add it directly as an application integration.

## Evaluation design and baseline status

The intended corpus is the user-selected LangSmith RAG evaluation tutorial URL. Its content was fetched to a temporary file with the existing scraper after installing its missing scraper-only dependencies under `/tmp`; no project dependency files were changed. The repository has no local `chroma_db` index, the application Python environment lacks the Chroma/embedding stack, and the existing evaluation runner expects a populated Chroma index and page-level gold labels. Scraped web content also has no page metadata, so the runner's page-level identifiers would collapse distinct chunks. Docker is installed on the Windows host, but its Linux engine is currently unavailable to this WSL distribution. Therefore no valid application retrieval baseline has been recorded yet; metric-only unit tests are not a substitute.

Before reporting baseline metrics, prepare a dedicated, isolated test index from the scraped webpage, assign stable source/chunk references, create labeled questions, and run the current dense retrieval path with the existing E5 model. Do not use the application's normal Chroma or MongoDB data for this benchmark. Report Recall@k, MRR, nDCG, hit rate, and per-query/aggregate retrieval latency with corpus, model, chunking, candidate k, and environment details.

## Incremental sequence

1. Make Docker engine access available in WSL and prepare an isolated test corpus/index; record current Chroma dense-only baseline.
2. Migrate only dense storage to PostgreSQL and verify dense retrieval parity against the Chroma baseline.
3. Implement only PostgreSQL BM25 retrieval and RRF fusion, behind a disabled-by-default feature/config switch.
4. Compare PostgreSQL dense-only and dense+BM25/RRF on the same labels; record quality and latency.
5. Decide whether to keep the change, then separately evaluate section expansion and reranking.
6. Migrate ingestion and generation components away from LangChain in small, independently reviewable slices.

