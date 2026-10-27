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

From the repository root, create and activate a virtual environment, then install the backend requirements:

```bash
cd Backend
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

The backend creates `Backend/data` and persists its Chroma index under `Backend/chroma_db` when it starts. Use a development database and index when experimenting.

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
