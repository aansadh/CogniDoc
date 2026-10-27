# RAG redesign plan

This is the active implementation plan for `feature/rag`. The previous five-question PostgreSQL experiments are historical reference data only; the requested deliverable is now a staged end-to-end backend redesign.

| Stage | Work | Status | Gate / output |
| --- | --- | --- | --- |
| 0 | Establish branch, architecture, and migration sequence | Done | `feature/rag`; PostgreSQL + pgvector + pg_textsearch; backend-only; MongoDB metadata and UI repo preserved |
| 1 | Add application-owned domain contracts and PostgreSQL lifecycle/schema | Done (code) | Explicit documents/chunks/hits/citations/answers, connection pool, migration, and active embedding-profile guard |
| 2 | Add source adapter registry, PDF/text/web adapters, structure-aware chunking, and direct embedding providers | Done (code) | Stable chunk IDs and source locators; E5 remains default with required prefixes; hosted/local-compatible provider boundary |
| 3 | Implement PostgreSQL dense and BM25 retrieval, shared session filtering, RRF, and optional reranking | Done (code) | Concurrent session-scoped retrieval, RRF and reranking before final context selection |
| 4 | Implement LangGraph query flow, context budgeting/history rehydration, provider adapter, typed answer, citation validation, and bounded repair | Done (code) | Persistent recent turns, token estimates/usage, structured output, quote/chunk validation, one repair then abstain |
| 5 | Wire upload, web scrape, query, file deletion, and session deletion routes; remove legacy Chroma/LangChain modules | Done (code) | Existing response keys retained; old RAG implementation removed; fresh DB required and Chroma data is not auto-migrated |
| 6 | Validate implementation and update setup/migration guidance | In progress | Docker migration and API flow have not been run; no performance results for the new pipeline yet |

## Guardrails

- Keep the current E5 model configurable as the initial default; make embedding profile and dimensions explicit so changing models cannot silently mix vectors.
- User approved PostgreSQL + pgvector with BM25, RRF, and a reranker as the target architecture.
- Keep test/evaluation corpora isolated from user data.
- Run supporting databases and other infrastructure in Docker; do not require host-installed database applications.
- Change one retrieval mechanism at a time and record quality and latency together.
- `docs/quickstart.md` documents the branch's target stack, startup configuration, and re-upload requirement after switching from Chroma.
