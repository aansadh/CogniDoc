# RAG redesign: proposed low-level design

**Status:** Proposed for review. No BM25 or LangGraph implementation is included in this document's accompanying change.

## Goals

- Replace the current tightly coupled LangChain RAG code with explicit, testable Python components.
- Keep provider and model choice configurable; keep the current E5 embedding profile until evaluation justifies changing it.
- Improve retrieval with dense and lexical candidates, deterministic fusion, and traceable source references.
- Keep each migration step small and compare it with a repeatable baseline.
- Use LangGraph to orchestrate bounded workflow steps, not to introduce an unconstrained autonomous agent loop.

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
    dense.py               # Chroma client adapter and dense query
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

1. Search Chroma for a configurable dense candidate pool.
2. Search a BM25 index over the same chunk IDs and access scope.
3. Fuse the ranked lists with reciprocal-rank fusion; retain channel ranks for diagnosis.
4. Deduplicate by stable chunk ID and optionally expand winning children to nearby parent/section context.
5. Rerank only when enabled and after candidate fusion; do not conflate reranking with fusion.
6. Select context by token budget, preserving citations and source locators.

BM25 is the first retrieval change after baseline and this LLD are approved. The initial BM25 implementation should be local and open source (for example, `rank-bm25`) unless index-size measurements justify a database-backed lexical index. Index update/delete behavior must follow document/session scope and be tested before enabling it in the query path.

## LangChain removal boundary

Remove direct application use of LangChain chains, document classes, splitters, embeddings wrappers, vector-store wrappers, retrievers, and loaders. Use standard Python dataclasses/Pydantic models, direct Chroma APIs, direct embedding/provider clients, and explicit algorithms.

There is a packaging constraint: the current LangGraph Python package declares `langchain-core` as a dependency. The proposal is to have **no LangChain APIs or abstractions in CogniDoc application code** while using LangGraph for orchestration. If “drop LangChain as a whole” means that no `langchain-core` distribution may be installed transitively either, that conflicts with the current official LangGraph package dependency and needs a separate decision before implementation.

## Evaluation design and baseline status

The intended corpus is the user-selected LangSmith RAG evaluation tutorial URL. Its content was fetched to a temporary file with the existing scraper after installing its missing scraper-only dependencies under `/tmp`; no project dependency files were changed. The repository has no local `chroma_db` index, the application Python environment lacks the Chroma/embedding stack, and the existing evaluation runner expects a populated Chroma index and page-level gold labels. Scraped web content also has no page metadata, so the runner's page-level identifiers would collapse distinct chunks. Therefore no valid application retrieval baseline has been recorded yet; metric-only unit tests are not a substitute.

Before reporting baseline metrics, prepare a dedicated, isolated test index from the scraped webpage, assign stable source/chunk references, create labeled questions, and run the current dense retrieval path with the existing E5 model. Do not use the application's normal Chroma or MongoDB data for this benchmark. Report Recall@k, MRR, nDCG, hit rate, and per-query/aggregate retrieval latency with corpus, model, chunking, candidate k, and environment details.

## Incremental sequence

1. Resolve environment/data setup and produce the current dense-only baseline on the tutorial corpus.
2. Finalize and approve this LLD; no retrieval implementation starts before approval.
3. Implement only the lexical index/query adapter and RRF fusion, behind a disabled-by-default feature/config switch.
4. Compare dense-only and dense+BM25/RRF on the same labeled set; record results and latency.
5. Decide whether to keep the change, then separately evaluate section expansion and reranking.
6. Migrate ingestion and generation components away from LangChain in small, independently reviewable slices.

## Approval questions

1. Does this package boundary and query graph match the intended scope?
2. Is the LangChain removal boundary acceptable, given LangGraph's current transitive `langchain-core` dependency?
3. Should the first lexical implementation use `rank-bm25` as a local in-process index?
4. Is the proposed tutorial webpage corpus acceptable for the first baseline, with an isolated test index and labeled questions derived from that page?
