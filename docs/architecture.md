# CogniDoc architecture

## Current system

CogniDoc is a FastAPI backend. Its UI is a separate repository at `query-smart-docs-ui`.

```text
Client
  -> FastAPI routes and auth/session middleware
  -> ingestion services
       -> PDF loader or web scraper
       -> text splitter
       -> embedding provider
       -> persistent Chroma collection
  -> query route
       -> dense Chroma search (optional local reranker)
       -> Hugging Face compatible chat endpoint
  -> MongoDB for user/session/file metadata
```

The current source uses LangChain integrations for document objects, splitting, embeddings, Chroma, and PDF loading. Defaults are configured in `Backend/core/config.py`. The active embedding default is `intfloat/e5-small-v2`; generation defaults to `microsoft/phi-4` through the configured Hugging Face compatible endpoint. The API remains the application boundary; the UI repository is not part of this RAG redesign. Supporting infrastructure for development and evaluation must run in Docker rather than host-installed database applications.

## Proposed direction

The approved module layout and graph flow are in `docs/rag-redesign-lld.md`. In brief:

- Represent documents, blocks, chunks, search hits, citations, and answers with explicit application-owned types.
- Keep ingestion adapters separate from normalization and chunking so new source types can be added without coupling them to retrieval.
- Put dense retrieval, lexical retrieval, ranking fusion, optional reranking, and context selection behind small interfaces.
- Use LangGraph for an explicit, bounded query workflow with typed state and observable nodes.
- Keep generation providers behind an adapter. Do not place provider SDK objects in graph state.
- Preserve per-session authorization and source locators in every retrieval channel.
- Use classes for stateful components and dependency/lifecycle boundaries; prefer simple functions for pure transformations and scoring.
- Migrate the RAG index toward PostgreSQL with `pgvector` plus `pg_textsearch`; keep MongoDB for current account/session/file metadata during this redesign.

The user approved the direction and clarified the object-oriented and Docker constraints. PostgreSQL is the only planned RAG index; the Chroma-versus-PostgreSQL comparison and staged rollout are recorded in the LLD and ADR.

## Data flow and boundaries

Ingestion should preserve source metadata through every step:

```text
source adapter -> canonical document/blocks -> normalize -> structure-aware chunks
              -> embedding -> vector index
              -> lexical indexing (planned)
```

At query time, both retrieval channels must use the same session scope and stable chunk identifiers. Fusion keeps original channel ranks for inspection. Context selection applies a token budget and retains source locators so validated answer citations point back to evidence. PostgreSQL storage migration is evaluated independently from BM25 to avoid conflating retrieval quality changes with a database change.

## Current evaluation limitation

The existing retrieval evaluator is page-oriented and depends on a populated Chroma index plus the embedding stack. It is not suitable for the selected PostgreSQL target or page-less webpage source. The new harness needs stable chunk-level references. PostgreSQL runs in Docker and has both required extensions; no retrieval baseline has been run yet. See `docs/run-log.md`.
