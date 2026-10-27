# CogniDoc quick start

## What this project contains

CogniDoc is a Python/FastAPI backend for creating sessions, ingesting documents or scraped web content, and answering questions over the content associated with a session. The UI is maintained in the separate `query-smart-docs-ui` repository.

Backend stack on `feature/rag`:

- **API:** FastAPI, served by Uvicorn.
- **Session and file metadata:** MongoDB.
- **RAG index:** PostgreSQL with pgvector dense search and pg_textsearch BM25. PostgreSQL and MongoDB run in Docker.
- **Embeddings:** Configurable local Sentence Transformers (default `intfloat/e5-small-v2`, with E5 query/passage prefixes) or an OpenAI-compatible embeddings endpoint.
- **Retrieval:** Session-filtered dense and BM25 retrieval in parallel, reciprocal-rank fusion, and optional cross-encoder reranking.
- **Answer generation:** Configurable OpenAI-compatible chat endpoint; the default model setting is `microsoft/phi-4`.
- **Ingestion:** Pluggable adapters for PDF, text, and web pages; paragraph/heading-aware chunking keeps source locations for citations.
- **Orchestration:** LangGraph over application-owned Python types. No LangChain APIs or Chroma are used by the application RAG path; `langchain-core` may still be installed transitively by LangGraph.
- **Conversation context:** Recent turns are persisted per session in PostgreSQL. The query path selects recent turns and evidence under a configured context budget, records token estimates/provider usage, and drops older turns when required. It does not silently summarize discarded turns.

## Prerequisites

- Python 3.12 (the Docker runtime version).
- Docker Engine with Compose.
- A Clerk configuration for authenticated API routes.
- An OpenAI-compatible chat endpoint and model; credentials depend on the provider. Ollama can be used as a local OpenAI-compatible endpoint.

## Install and configure

Start the supporting database services with Docker Compose from `Backend`:

```bash
cd Backend
docker compose up -d mongo postgres
docker compose ps
```

MongoDB is published only on `127.0.0.1:27017`; PostgreSQL is published only on `127.0.0.1:5433`. The PostgreSQL image includes `pgvector` and `pg_textsearch`, and Compose initializes both extensions. The default PostgreSQL password is for local development only; do not expose these ports beyond the host.

From `Backend`, create and activate a virtual environment, then install the backend requirements. The default local E5 embedder and cross-encoder reranker use CPU PyTorch; using API-backed embeddings and disabling the reranker can avoid loading those local models at runtime.

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch
python -m pip install -r requirements.txt
```

Create `Backend/.env` with the required settings. Keep real credentials out of version control:

```dotenv
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB=cognidoc
CLERK_SECRET_KEY=your-clerk-secret
JWT_SECRET=replace-with-a-long-random-secret
HUGGINGFACE_API_KEY=your-inference-api-key
HF_INFERENCE_API_URL=your-compatible-chat-completions-endpoint
RAG_POSTGRES_DSN=postgresql://cognidoc:cognidoc-local-only@localhost:5433/cognidoc
```

Optional model and retrieval settings use the defaults in `Backend/core/config.py`; for example:

```dotenv
EMBEDDING_PROVIDER=huggingface
EMBEDDING_MODEL=intfloat/e5-small-v2
HF_CHAT_MODEL=microsoft/phi-4
RAG_CONTEXT_WINDOW_TOKENS=8192
RAG_ANSWER_RESERVE_TOKENS=1200
RAG_RERANKER_ENABLED=true
# For an OpenAI-compatible local embeddings endpoint such as Ollama:
# EMBEDDING_PROVIDER=openai-compatible
# EMBEDDING_API_BASE_URL=http://localhost:11434/v1
# EMBEDDING_MODEL=nomic-embed-text
# EMBEDDING_DIMENSION=768
```

The default RAG PostgreSQL DSN above is for local development only. The schema and required extensions are initialized at application startup. MongoDB continues to store account/session/file metadata; PostgreSQL stores chunks, embeddings, BM25 index data, and recent conversation turns.

The Chroma index is no longer read or written by the application. There is no automatic Chroma-to-PostgreSQL migration. Re-upload the source documents to index them in PostgreSQL; existing MongoDB file metadata alone cannot reconstruct the original content.

## Run the API

From `Backend`, with the virtual environment active:

```bash
uvicorn server:app --reload
```

Open `http://127.0.0.1:8000/docs` for the FastAPI interactive API documentation. Authenticated routes require the configured credentials and session headers/tokens.

## Run the historical retrieval metric and fusion checks

From `Backend`:

```bash
python -m unittest discover -s tests -v
```

The five-question PostgreSQL retrieval experiments in `docs/run-log.md` are historical and directional; they are not a baseline for the new structure-aware chunker and production pipeline.
The old labels refer to the previous chunker. The benchmark now fails fast on stale chunk IDs; regenerate the chunk list and relabel before using it for the new pipeline.

See `docs/rag-redesign-lld.md` for the package contracts, bounded graph flow, storage profile behavior, and design trade-offs.

Stop the Docker services when finished:

```bash
cd Backend
docker compose down
```
