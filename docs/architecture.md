# CogniDoc architecture

## Application boundary

CogniDoc is a Python/FastAPI backend. Its UI remains in the separate `query-smart-docs-ui` repository. This branch replaces the backend RAG path while keeping MongoDB as the owner of existing user, session, and file metadata.

## RAG ingestion

```text
PDF / text / web adapter
  -> canonical document blocks
  -> paragraph and heading-aware chunks with source locations
  -> configured embedding adapter
  -> PostgreSQL chunk rows
       ├─ pgvector index for dense retrieval
       └─ pg_textsearch BM25 index over heading + content
```

`SourceAdapterRegistry` decouples source extraction from chunking and indexing. PDF, plain text, and web adapters are implemented first. New formats can return the same `CanonicalDocument` and `ContentBlock` types without changing retrieval. Chunk IDs are hashes of document identity, text, heading, and source locations; list position is metadata only.

## RAG query

```text
Session-scoped question + recent turns
  -> LangGraph query workflow
  -> dense and BM25 search in parallel with the same session filter
  -> reciprocal-rank fusion
  -> optional cross-encoder reranking
  -> token-budgeted evidence + recent conversational history
  -> OpenAI-compatible chat endpoint
  -> validated structured answer and citations (one repair attempt, then abstain)
```

`RagQueryService` reloads recent session turns from PostgreSQL. The context budget keeps evidence for the current question first, then newest history, and reserves output tokens. Older turns may be dropped; they are not summarized. Estimated prompt tokens, configured capacity, dropped turn/chunk counts, provider token usage, and stage timings are returned as `context_usage` metadata. Source history is conversational context only and cannot support citations.

The answer format contains `answer`, `citations`, and `insufficient_evidence`. Each citation must identify a retrieved chunk and include a verbatim quote from it. The API preserves the UI-facing `response`, `sources`, and `citations` keys and adds abstention/context metadata.

## Persistence and model profiles

PostgreSQL is the only RAG index. It stores chunks, source metadata, vectors, and BM25-searchable text. MongoDB still stores account/session/file records. Session scope is applied inside both SQL retrieval paths and on deletion.

The active embedding profile records provider, model, dimensions, and preprocessing. Startup refuses to query a populated index with a different profile; rebuild/re-embedding is required before changing incompatible models. PostgreSQL, MongoDB, and their extensions run through Docker Compose. The API can run in the activated Python virtual environment.

## Models and runtime

The initial local embedding default remains `intfloat/e5-small-v2`, with `query:` and `passage:` prefixes and normalized vectors. An OpenAI-compatible embedding endpoint is also supported. Chat generation uses a configurable OpenAI-compatible URL, API key, and model; this includes compatible hosted endpoints and Ollama. The cross-encoder reranker can be disabled or switched by configuration. Local Sentence Transformers embedding/reranking uses CPU PyTorch; remote embedding providers avoid loading those local models at runtime.

## Migration and current limits

There is no automatic import from `chroma_db`. Re-upload source documents to index them in PostgreSQL; MongoDB file metadata cannot reconstruct missing source content. This branch’s implementation has not yet been run against the live API or a fresh PostgreSQL migration. The historical five-question retrieval figures in `docs/run-log.md` predate the new chunker and pipeline and are not its baseline.

See `docs/rag-redesign-lld.md` for contracts and decisions, `docs/plan.md` for the implementation stages, and `docs/quickstart.md` for setup.
