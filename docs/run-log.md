# RAG redesign run log

Record each discrete run or implementation change here. A metric-only unit test run must not be represented as a retrieval benchmark.

| Run | Observation | Decision / change | Problem addressed | Validation and limits | Status |
| --- | --- | --- | --- | --- | --- |
| 2026-10-27 — planning and baseline preparation | The existing scraper retrieved the LangSmith tutorial (about 49,100 characters / 8,537 words). The repository has no local `chroma_db` index; the app environment lacks Chroma and embedding dependencies. The existing evaluator uses page identifiers, while scraped pages have no page metadata. | Created `rag-redesign`; added the quick start, architecture, plan, run log, onboarding instructions, and a proposed LLD. Scraper-only dependencies were installed under `/tmp`; project requirements were not changed. No BM25 code was started. | Establishes onboarding and explains why the requested dense baseline cannot yet produce valid retrieval metrics. | `python -m unittest discover -s tests -v`: 6 tests passed. These validate metric calculations only. Scrape succeeded. Dense retrieval metrics were not run. | Awaiting LLD approval and isolated baseline environment setup. |
