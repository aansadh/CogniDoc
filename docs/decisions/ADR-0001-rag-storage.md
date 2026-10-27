# ADR-0001: RAG retrieval storage

- **Status:** Accepted recommendation; implement after the current dense baseline is recorded.
- **Date:** 2026-10-27

## Context

The current backend stores vectors in embedded Chroma and keeps account, session, and file metadata in MongoDB. The planned retrieval flow needs both semantic search and BM25 keyword search. Infrastructure for development and evaluation must run in Docker. The migration must be measured in separate steps so a storage change is not mistaken for a retrieval-quality improvement.

## Options considered

| Choice | Benefits | Costs / limits |
| --- | --- | --- |
| Chroma | Existing integration; simple vector-store API and metadata filters; can run as a server in Docker. Lowest effort for a baseline using current code. | Does not provide the planned PostgreSQL BM25 path; dense and lexical indexes need separate stores or application-side synchronization. Metadata already lives in MongoDB. |
| PostgreSQL with `pgvector` and built-in full-text search | One SQL store for chunk text, metadata, and vectors; transactions/joins; exact and approximate vector search; Docker-friendly. Native full-text search provides tokenization and ranked retrieval. | Native `ts_rank`/`ts_rank_cd` is not BM25. Exact SQL ranking is not a direct substitute if BM25 is a requirement. Approximate vector search with filters needs careful recall testing. |
| PostgreSQL with `pgvector` and `pg_textsearch` | Keeps chunk content and both indexes in PostgreSQL; `pgvector` supplies dense similarity and `pg_textsearch` supplies BM25-ranked retrieval. `pg_textsearch` uses the PostgreSQL License. | Requires a PostgreSQL 17 or 18 image with extensions installed and `pg_textsearch` preloaded. Adds SQL schema/migrations and database operations. MongoDB remains for existing application metadata in this iteration. |

## Decision

Use PostgreSQL with `pgvector` and `pg_textsearch` as the target RAG index. Keep MongoDB for existing session/file/account metadata during this redesign; a migration of that data is out of scope.

This choice fits the intended hybrid retrieval more closely than Chroma because each chunk's text, metadata, embedding, and BM25 index can be updated together. PostgreSQL's built-in full-text search remains a viable lower-complexity fallback if BM25 is later dropped as a requirement.

## Rollout sequence

1. Record the current dense-only Chroma baseline using an isolated Docker-based evaluation environment.
2. Add the PostgreSQL service/extension in Docker and migrate only the dense retrieval adapter and chunk records.
3. Compare PostgreSQL dense results against the Chroma baseline using identical chunks, embeddings, and queries.
4. Add BM25 using `pg_textsearch`, then combine dense and lexical ranks with RRF and compare against the PostgreSQL dense-only baseline.
5. Keep Chroma support only as long as it is needed for the comparison or a rollback path; remove it in a separate reviewed change after parity and migration behavior are demonstrated.

## Consequences and risks

- Database-side BM25 avoids rebuilding an in-process lexical index in every backend worker and maintains lexical data alongside chunks.
- PostgreSQL becomes a new infrastructure service while MongoDB remains. This does not reduce the total database count in this iteration.
- `pg_textsearch` release compatibility and extension preload configuration must be pinned in the Docker image and verified in CI.
- pgvector documents that filtering on approximate indexes can reduce results because metadata filters are applied after index scans. Session-scoped recall and latency must be measured; exact search, iterative scans, partial indexes, or partitioning may be more suitable depending on corpus size and tenant distribution.
- Storage migration and BM25 rollout are separate evaluation steps, so retrieval-quality changes remain attributable.

## References

- [pgvector features, indexes, Docker support, and filtered ANN caveat](https://github.com/pgvector/pgvector)
- [pg_textsearch: supported PostgreSQL versions, BM25 API, preload requirement, and PostgreSQL License](https://github.com/timescale/pg_textsearch)
- [PostgreSQL full-text search](https://www.postgresql.org/docs/current/textsearch-intro.html)
- [Chroma Docker deployment](https://docs.trychroma.com/deployment/docker)
