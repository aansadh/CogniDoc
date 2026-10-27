# RAG Pipeline Change Log

This table summarizes each focused change made to the RAG pipeline branch. Detailed observations, decisions, and tradeoffs are recorded in [RAG pipeline decisions](RAG_PIPELINE_DECISIONS.md).

| Run | Change | Observation addressed | Outcome / tradeoff | Commit |
| --- | --- | --- | --- | --- |
| 1 | Add configurable retrieval and inference settings | The pipeline hardcoded candidate count, final context count, relevance cutoff, and chat model; settings exposed an HF URL but the pipeline read a differently named environment variable. | Centralizes model selection and tunable retrieval controls while retaining existing model defaults. | `4b2a049` |
| 2 | Improve retrieval, add citations, and harden inference | The pipeline accepted weak candidates when only the best score passed, generation got unlabelled context, and inference configuration/timeouts were incomplete. | Filters each candidate, reranks a wider pool, returns source labels and citation metadata, and uses the configured model/URL with a timeout. Reranking adds local compute. | `0923d2e` |
| 3 | Add a local retrieval-metric baseline | There was no test suite or repeatable way to compare retrieval changes. | Adds metric unit tests and a local Chroma benchmark runner. Real quality scores still require a labeled dataset built from representative project documents. | `baf079f` |
