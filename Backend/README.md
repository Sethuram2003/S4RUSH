# S4RUSH Backend

AI-Accelerated ECC-to-S/4HANA Migration Platform — FastAPI backend.

## What it does

Clients upload their SAP migration documents (process docs, ABAP code dumps, data models, simplification lists). The backend:

1. Parses files (PDF, CSV, Excel, Word, TXT, Markdown)
2. Splits into chunks and embeds them with Ollama `nomic-embed-text`
3. Stores vectors in a FAISS index on disk
4. Exposes a LangGraph agent (powered by Ollama LLM) with a RAG tool that searches the vector store
5. The agent answers migration questions using the client's own documents

## Prerequisites

- Python 3.13+
- [Ollama](https://ollama.com) running locally with:
  - `nomic-embed-text` (embeddings): `ollama pull nomic-embed-text`
  - Any LLM model (default `llama3.1:8b`): `ollama pull llama3.1:8b`

## Setup

```bash
cd Backend
uv sync
```

## Run

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs at http://localhost:8000/docs

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/upload` | Upload a single file, parse + vectorize |
| POST | `/api/upload/batch` | Upload multiple files |
| POST | `/api/chat` | Query the migration agent (full response) |
| POST | `/api/chat/stream` | Query the agent with SSE streaming |
| GET | `/api/documents` | List indexed documents |
| GET | `/api/health` | System health check |

## Configuration

All settings via environment variables:

| Var | Default | Description |
|-----|---------|-------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API endpoint |
| `OLLAMA_LLM_MODEL` | `llama3.1:8b` | LLM model for the agent |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model |
| `S4RUSH_UPLOAD_DIR` | `./uploads` | Where uploaded files are stored |
| `S4RUSH_VECTOR_DIR` | `./vector_store_data` | FAISS index storage |

## Architecture

```
Client uploads file
       |
       v
  /api/upload
       |
       v
 document_loader.py  -- parse PDF/CSV/Excel/DOCX/TXT -> LangChain Documents
       |
       v
 vector_store.py     -- embed with Ollama nomic-embed-text -> FAISS index
       |
       v
  (FAISS index on disk)
       |
       v
 migration_agent.py  -- LangGraph agent with search_documents RAG tool
       |
       v
  /api/chat           -- agent.invoke() -> answer with citations
  /api/chat/stream    -- agent.astream_events() -> SSE token stream
```