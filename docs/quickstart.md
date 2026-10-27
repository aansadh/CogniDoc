# CogniDoc quick start

## What this project contains

CogniDoc is a Python/FastAPI backend for creating sessions, ingesting documents or scraped web content, and answering questions over the content associated with a session. The UI is maintained in the separate `query-smart-docs-ui` repository.

Current backend stack:

- **API:** FastAPI, served by Uvicorn.
- **Session and file metadata:** MongoDB.
- **Vector retrieval:** Chroma with a local `chroma_db` persistence directory.
- **Embeddings:** Sentence Transformers through the Hugging Face integration; default model `intfloat/e5-small-v2`.
- **Answer generation:** Hugging Face compatible inference endpoint; default model `microsoft/phi-4`.
- **Ingestion:** PyMuPDF for PDFs and the project web scraper for static web pages.
- **Current orchestration/retrieval integrations:** LangChain packages. The planned RAG redesign will replace these application-level integrations with direct Python components and LangGraph; that migration has not been implemented yet.

## Prerequisites

- Python 3.10 or later.
- A reachable MongoDB instance.
- A Clerk configuration for authenticated API routes.
- A Hugging Face compatible inference endpoint and API key for answer generation.

## Install and configure

Start the supporting database services with Docker Compose from `Backend`:

```bash
cd Backend
docker compose up -d mongo postgres
docker compose ps
```

MongoDB is published only on `127.0.0.1:27017`; PostgreSQL is published only on `127.0.0.1:5433`. The PostgreSQL image includes `pgvector` and `pg_textsearch`, and Compose initializes both extensions. The default PostgreSQL password is for local development only; do not expose these ports beyond the host.

From the repository root, create and activate a virtual environment, then install the backend requirements:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create `Backend/.env` with the required settings. Keep real credentials out of version control:

```dotenv
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB=cognidoc
CLERK_SECRET_KEY=your-clerk-secret
JWT_SECRET=replace-with-a-long-random-secret
HUGGINGFACE_API_KEY=your-inference-api-key
HUGGINGFACE_INFERENCE_API_URL=your-compatible-chat-completions-endpoint
```

Optional model and retrieval settings use the defaults in `Backend/core/config.py`; for example:

```dotenv
EMBEDDING_PROVIDER=huggingface
EMBEDDING_MODEL=intfloat/e5-small-v2
HF_CHAT_MODEL=microsoft/phi-4
```

The current backend still creates `Backend/data` and uses embedded Chroma at `Backend/chroma_db`; it has not yet been migrated to PostgreSQL. PostgreSQL is the selected RAG store for the redesign and evaluation work. MongoDB remains the current metadata store.

## Run the API

From `Backend`, with the virtual environment active:

```bash
uvicorn server:app --reload
```

Open `http://127.0.0.1:8000/docs` for the FastAPI interactive API documentation. Authenticated routes require the configured credentials and session headers/tokens.

## Run the existing retrieval metric unit tests

From `Backend`:

```bash
python -m unittest discover -s tests -v
```

These tests validate metric calculations. The retrieval evaluation script also needs a populated Chroma index and a JSON file of questions with relevant source references:

```bash
python -m scripts.evaluate_retrieval --dataset path/to/questions.json --index-path chroma_db
```

See `docs/rag-redesign-lld.md` for the proposed redesign and the baseline blockers found while preparing the first evaluation.

Stop the Docker services when finished:

```bash
cd Backend
docker compose down
```
