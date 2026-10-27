# RAG redesign plan

This is the active incremental plan. Update each status and the run log as work completes.

| Step | Work | Status | Gate / output |
| --- | --- | --- | --- |
| 0 | Select a static webpage and capture it using the existing scraper | Done | LangSmith RAG evaluation tutorial captured to temporary storage |
| 1 | Establish a dense retrieval baseline and a repeatable golden set | Done | Five manually labeled questions, 55 scraped chunks, evaluator image uses a dedicated Docker virtual environment, and baseline results recorded in `docs/run-log.md` |
| 2 | Review and approve the low-level design | Done | User approved direction; constraints and storage recommendation are in `docs/rag-redesign-lld.md` |
| 3 | Implement PostgreSQL dense retrieval in the application | Not started | Verify against the pre-change evaluation harness before changing retrieval ranking |
| 4 | Implement PostgreSQL BM25 retrieval and RRF fusion | In progress | Add lexical candidate retrieval and reciprocal-rank fusion to the isolated evaluator first; compare with the dense-only metrics on the same labels and E5 profile |
| 5 | Evaluate parent-section expansion and reranking separately | Not started | Only proceed if measurements justify each addition |
| 6 | Migrate ingestion and generation away from LangChain application APIs | Not started | Split into small changes after retrieval evaluation |
| 7 | Add additional source adapters and context rehydration | Not started | Separate design and evaluation work |

## Guardrails

- Do not change the embedding model before measuring the existing model on the golden set.
- Do not implement BM25 until the user approves the LLD.
- Keep the test corpus/index isolated from development or user data.
- Run supporting databases and other infrastructure in Docker; do not require host-installed database applications.
- Change one retrieval mechanism at a time and record quality and latency together.
- `docs/quickstart.md` describes the current backend setup, not the future target architecture.
