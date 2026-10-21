# RAG Pipeline Change Log

This table summarizes each focused change made to the RAG pipeline branch. Detailed observations, decisions, and tradeoffs are recorded in [RAG pipeline decisions](RAG_PIPELINE_DECISIONS.md).

| Run | Change | Observation addressed | Outcome / tradeoff | Commit |
| --- | --- | --- | --- | --- |
| 1 | Add configurable retrieval and inference settings | The pipeline hardcoded candidate count, final context count, relevance cutoff, and chat model; settings exposed an HF URL but the pipeline read a differently named environment variable. | Centralizes model selection and tunable retrieval controls while retaining existing model defaults. | Pending |
| 2 | Add candidate filtering, optional reranking, and source-aware context | The pipeline accepted every result if only the best score cleared the threshold, and generation received unlabelled text. | Filters candidates individually, reranks a wider pool, bounds context to the final set, and returns citation metadata. Adds a small reranking cost when enabled. | Pending |
| 3 | Harden inference calls and document operational constraints | Requests had no timeout and the embedding index cannot safely change model/profile without re-embedding stored chunks. | Uses configured endpoint/model and timeout; documents how to evaluate and migrate embedding profiles safely. | Pending |
