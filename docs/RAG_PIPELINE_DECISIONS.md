# RAG Pipeline: Observations and Decisions

## Scope

This branch improves the existing backend RAG path without changing the frontend or replacing Chroma. The goal is better retrieval precision and more attributable answers while keeping model choices configurable and preserving current persisted embeddings.

## Baseline observations

| Area | Observation | Problem area |
| --- | --- | --- |
| Embeddings | `embedding_provider` and `embedding_model` are configurable, but the default is `intfloat/e5-small-v2`, whose model card calls for `query:` and `passage:` prefixes. The current LangChain embedding calls pass raw text. | Retrieval quality can suffer from using the asymmetric retrieval model outside its documented format. |
| Persisted vectors | Chroma persists embeddings across restarts, while uploaded source files are cleaned up after indexing. | Changing model or text prefixes without re-embedding creates a mixed or incompatible index. Existing source text may not be available for a full rebuild. |
| Retrieval | Search asks for five chunks and only checks whether the first relevance score exceeds `0.3`; all five are then sent to generation. | Weak candidates can dilute context; the fixed pool offers no second-stage ordering. |
| Grounding | Retrieved text is concatenated without citation labels. Sources are reduced to filename/page strings and de-duplicated through a set. | The model cannot point back to a particular retrieved passage, and citation ordering is unstable. |
| Generation | The model is hardcoded in `pipeline.py`; the configured HF inference URL is not read from `Settings`; HTTP requests have no timeout. | Model configuration is fragmented and an inference call can occupy a worker indefinitely. |

## Run 1 — configuration surface

### Decision

Add settings for chat model, inference timeout, candidate count, final context count, relevance threshold, and reranker selection. Keep the current generation model as the default to avoid changing answer behavior without a benchmark. Keep embedding provider/model selection intact.

### Problem addressed

This makes retrieval and generation decisions tunable through the existing settings convention, rather than editing code for every model or k/threshold experiment. It also allows the inference URL already declared in settings to be used consistently in the pipeline.

### Model tradeoffs

The chosen reranker default is `cross-encoder/ms-marco-MiniLM-L6-v2`: it is an openly available Apache-2.0 cross-encoder trained for passage ranking and is substantially smaller than a generative model. It runs locally after initial model loading, so it adds CPU work and first-use model load latency; it can be disabled or replaced through settings. This is a ranking model, not an embedding model or answer generator. [Model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)

The current `microsoft/phi-4` generation model remains the default, but is now configurable. A smaller open-weight chat model such as `Qwen/Qwen2.5-7B-Instruct` is a candidate when endpoint availability and latency matter; its Apache-2.0 license and instruction-tuned format are attractive, but this branch does not switch to it without answer-quality evaluation against this project's documents. [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)

## Run 2 — retrieval and citations

### Decision

Retrieve a larger configurable candidate pool, drop every candidate below the relevance threshold, optionally rerank the survivors with the configured cross-encoder, and send only the configured final number to generation. Keep dense relevance as the first-stage gate because reranker scores have a different scale and should not reuse the vector threshold.

Format context with stable per-response citation labels and return matching citation metadata (file, page, file ID, and chunk index). Preserve the existing `response` and `sources` response fields for frontend compatibility, adding citations as a new field.

### Problem addressed

This addresses noisy top-k context and untraceable answer claims. Reranking improves ordering after broad retrieval; per-candidate thresholding prevents weak nearest neighbors from automatically entering the prompt. Citations make each retrieved passage addressable in the returned answer.

### Tradeoff

The second-stage model increases warm-query latency and uses local CPU/GPU. Settings allow it to be disabled or changed. The default candidate/final counts are starting values, not universal optima; they should be tuned on a labeled question set.

## Deferred embedding migration

### Decision

The query path now reads the configured HF inference URL and chat model from settings and sends a finite request timeout. The current provider protocol and default generation model are retained. This branch does not silently change the embedding model or E5 text formatting.

### Problem addressed

Configuration now has one source of truth, and stalled upstream requests are bounded. Avoiding an implicit embedding-format migration keeps existing Chroma vectors searchable by the same embedding behavior that created them.

### Required next step for embedding changes

E5's model card says retrieval inputs should use `query:` and `passage:` prefixes and warns that omitting them degrades retrieval. [E5 model card](https://huggingface.co/intfloat/e5-small-v2/blob/main/README.md) A future migration should introduce a versioned embedding profile and re-embed all stored chunks before switching query encoding. Since uploaded source files are deleted after ingestion, migration should first confirm that the persisted Chroma documents and metadata are sufficient to rebuild embeddings, or change ingestion retention/storage policy. Do not mix old and new embedding profiles in one collection.

## Evaluation plan

Before tuning the defaults or changing embedding/generation models, record representative questions with expected source files/pages. Compare retrieval recall at candidate k, reranked precision in the final context, answer faithfulness, abstention behavior, and p50/p95 latency by pipeline stage. Include exact names/dates, paraphrases, multi-page questions, no-answer questions, scanned PDFs, and table-heavy PDFs.

## Operational limitations

- The current PDF loader extracts text but does not provide OCR/layout understanding for scanned or complex PDFs.
- Chunking remains character-based; section-aware or token-aware chunking should be evaluated after retrieval metrics exist.
- Chroma is still a local persistent store. Multi-instance deployments need a deliberate shared-store design.
- The UI preview was unavailable during the initial repository walkthrough, so response compatibility is inferred from backend response fields and should be checked against the actual frontend when accessible.
