# S4RUSH — AI-Accelerated ECC-to-S/4HANA Migration

**Automate the most labor-intensive phases of SAP migration using AI agents, RAG, and structured analysis.**

---

## Why This Application Exists

SAP ECC (ERP Central Component) reaches end-of-maintenance in 2027 (extended to 2030 with premium fees). Every organization running ECC must migrate to SAP S/4HANA — but a typical migration takes 12-18 months and costs $5M-$50M+.

The cost comes from manual, repetitive work that fills hundreds of consultant hours:

| Phase | Manual Pain Point | Time Sink |
|-------|-------------------|-----------|
| Fit-Gap Analysis | Consultants read hundreds of process docs and manually compare ECC vs S/4HANA | 2-4 months |
| Custom Code Remediation | 10,000-100,000+ custom ABAP objects each scanned against the simplification list | 4-8 months |
| RICEF Inventory | Manually cataloging Reports, Interfaces, Conversions, Enhancements, Forms | 2-3 months |
| Data Migration Mapping | Mapping fields from hundreds of ECC tables to S/4HANA structures by hand | 3-6 months |

**S4RUSH solves this by replacing manual reading, comparing, and mapping with AI-powered automation.**

---

## What It Does

S4RUSH uses a **LangChain Deep Agent** architecture with 4 specialized subagents, each handling one migration bottleneck:

### 1. Fit-Gap Analysis (fit_gap_specialist)
- Ingests all client process documentation and the S/4HANA simplification list into a FAISS vector database
- Uses RAG (Retrieval-Augmented Generation) to compare ECC "As-Is" processes against S/4HANA standard functionality
- Auto-generates a structured gap report classifying each process as:
  - **Covered** — S/4HANA handles it out-of-box
  - **Configuration** — S/4HANA can support it with customizing
  - **Custom Development** — requires rewriting custom ABAP code
- Includes effort estimates and actionable recommendations per gap

### 2. ABAP Code Remediation (code_remediation_specialist)
- Scans custom ABAP source code for deprecated tables (BSEG, BSID, KNC1, MBEW, etc.)
- Identifies obsolete function modules (REUSE_ALV_GRID_DISPLAY, SD_SALES_DOCUMENT_READ, etc.)
- Detects user-exits that must migrate to BAdIs
- Generates S/4HANA-compatible replacement recommendations with step-by-step remediation steps

### 3. RICEF Classification (ricef_classifier)
- Classifies all custom objects (Reports, Interfaces, Conversions, Enhancements, Forms) as:
  - **Keep** — compatible as-is
  - **Modify** — needs remediation
  - **Retire** — redundant or replaced by S/4HANA standard
- Assigns confidence scores (0.0-1.0) with reasoning for each decision

### 4. Data Migration Mapping (data_mapping_specialist)
- Maps ECC source table fields to S/4HANA target table fields
- Identifies direct mappings, transformations, new fields, and deprecated fields
- Handles key migrations: BSEG to ACDOCA, KNA1 to BUT000 (Business Partner), MBEW to NSDM_V

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Frontend (React 19 + Vite)                │
│  Document Manager | Phase Analysis | Report Viewer | Chat   │
└──────────────────────────┬──────────────────────────────────┘
                           │ REST API + SSE
┌──────────────────────────▼──────────────────────────────────┐
│                   Backend (FastAPI)                          │
│                                                               │
│  Upload → Vectorize → RAG Search → Deep Agent → Structured   │
│                                        Report                 │
│                                                               │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │         Deep Agent Orchestrator (LangGraph)             │ │
│  │  Delegates to 4 SubAgents via task() tool                │ │
│  └──────┬───────┬───────┬───────┬──────────────────────────┘ │
│     ┌───▼──┐ ┌──▼───┐ ┌─▼────┐ ┌▼───────┐                    │
│     │FitGap│ │Code  │ │RICEF │ │Data    │                    │
│     │Agent │ │Remed │ │Agent │ │Mapping │                    │
│     └──────┘ └──────┘ └──────┘ └────────┘                    │
│                                                               │
│  Each subagent has access to:                                 │
│  - search_documents (RAG over uploaded docs via FAISS)       │
│  - get_ecc_system_data (mock ECC system inventory)           │
│  - get_abap_source_code (ABAP source code reader)            │
│                                                               │
│  Pydantic validation + retry loop ensures structured output   │
└──────────────────────────┬──────────────────────────────────┘
                           │ Ollama API
┌──────────────────────────▼──────────────────────────────────┐
│                   Ollama (Local LLM)                         │
│  Model: glm-5.2:cloud (LLM) + nomic-embed-text (embeddings)  │
│  LangSmith tracing enabled for workflow visualization       │
└─────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

- **LangChain Deep Agents** — the orchestrator delegates to specialized subagents, each with its own system prompt and tool access. This mirrors how SAP consulting teams work (a lead consultant coordinates specialists).
- **FAISS Vector Store** — all uploaded documents are chunked, embedded with Ollama `nomic-embed-text`, and stored in FAISS for fast semantic search. The agent queries this via the `search_documents` tool.
- **Pydantic Validation + Retry** — the LLM output is validated against Pydantic schemas. If validation fails, the exact error is sent back to the agent with instructions to fix it. Retries up to 3 times.
- **Mock Mode** — when no LLM is available, each phase returns deterministic mock analysis based on the generated ECC data. This allows testing the full UI without an LLM.
- **LangSmith Tracing** — every LLM call, tool invocation, and agent step is traced to LangSmith for workflow debugging and optimization.
- **Unique Thread IDs** — each phase invocation gets a unique checkpointer thread_id so previous runs don't leak context.

---

## Workflow

1. **Upload Documents** — the client uploads ECC system documentation (process docs, ABAP code exports, simplification lists, data models). Supported formats: PDF, CSV, Excel, Word, TXT, Markdown, JSON. Files are chunked and embedded with Ollama `nomic-embed-text` into FAISS.

2. **Generate Mock Data (Optional)** — for testing, generate a realistic mock ECC 6.0 system inventory (26 ABAP objects, 8 enhancements, 10 interfaces, 6 forms, 6 module process docs, 25 simplification items).

3. **Run Analysis Phases** — select a module (FI, MM, SD, PP, HR, CO, or ALL) and run any of the 4 phases:
   - **Mock mode** — instant, deterministic results from the mock data (no LLM needed)
   - **Live mode** — the deep agent invokes the LLM, searches documents via RAG, and produces AI-powered analysis

4. **View Report** — the report endpoint runs all 4 phases and consolidates them into a single professional migration assessment with:
   - Executive summary with risk level and effort estimate
   - Fit-gap analysis per module
   - Code remediation grouped by issue type
   - RICEF classification (keep/modify/retire)
   - Data migration field mappings
   - Prioritized recommendations

5. **Agent Chat** — ask the deep agent ad-hoc questions about the migration. It searches uploaded documents and delegates to specialists as needed.

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI, Python 3.13 |
| AI Framework | LangChain 1.x, LangGraph, LangChain Deep Agents |
| LLM | Ollama (glm-5.2:cloud) |
| Embeddings | Ollama nomic-embed-text |
| Vector Store | FAISS (file-based persistence) |
| Document Parsing | PyPDF, python-docx, openpyxl, pandas |
| Validation | Pydantic v2 |
| Tracing | LangSmith |
| Frontend | React 19, Vite |
| Icons | Custom SVG line-art set |

---

## Getting Started

### Prerequisites

- Python 3.13+
- Node.js 20+
- Ollama running locally with `glm-5.2:cloud` (LLM) and `nomic-embed-text` (embeddings) models

```bash
# Install Ollama models
ollama pull nomic-embed-text
ollama pull glm-5.2:cloud
```

### Backend

```bash
cd Backend
uv sync                          # Install Python dependencies
cp .env.example .env             # Configure Ollama URL, LangSmith keys
uv run uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd Frontend
npm install
npm run dev                      # Starts on http://127.0.0.1:5173
```

### Environment Variables (Backend/.env)

```ini
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_LLM_MODEL=glm-5.2:cloud
OLLAMA_EMBED_MODEL=nomic-embed-text

# LangSmith Tracing (optional, for workflow visualization)
LANGSMITH_TRACING=true
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your-key
LANGSMITH_PROJECT=S4RUSH
```

---

## Project Structure

```
S4RUSH/
├── README.md                         # This file
├── .gitignore
├── Backend/
│   ├── pyproject.toml                # Dependencies (uv)
│   ├── .env                          # Environment config (not tracked)
│   ├── app/
│   │   ├── main.py                   # FastAPI entrypoint
│   │   ├── config.py                 # Configuration + .env loading
│   │   ├── api/
│   │   │   ├── upload_routes.py      # POST /api/upload
│   │   │   ├── chat_routes.py        # POST /api/chat, /api/chat/stream
│   │   │   ├── phase_routes.py       # POST /api/phases/run
│   │   │   ├── report_routes.py      # GET /api/report
│   │   │   ├── mock_routes.py        # POST /api/mock-data/generate
│   │   │   ├── info_routes.py        # GET /api/health, /api/documents
│   │   │   └── schemas.py           # Pydantic models for all phases
│   │   └── services/
│   │       ├── document_loader.py   # PDF/CSV/Excel/DOCX/TXT/MD parser
│   │       ├── vector_store.py      # FAISS + Ollama embeddings
│   │       ├── mock_data.py          # Mock ECC system generator
│   │       ├── migration_tools.py   # RAG search + ECC data tools
│   │       ├── migration_agent.py   # Deep agent orchestrator + 4 subagents
│   │       ├── phase_service.py      # Phase execution + Pydantic validation
│   │       └── report_service.py    # Consolidated report generator
│   └── uploads/                      # Uploaded files (not tracked)
└── Frontend/
    ├── vite.config.js                # Vite + API proxy to :8000
    ├── src/
    │   ├── App.jsx                   # Main app with sidebar nav
    │   ├── Icons.jsx                 # Custom SVG icon set
    │   ├── DocumentManager.jsx       # Upload + document management
    │   ├── PhaseAnalysis.jsx         # 4-phase analysis dashboard
    │   ├── ReportViewer.jsx          # Professional report viewer
    │   ├── api.js                     # API client functions
    │   └── index.css                 # Complete design system
    └── package.json
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check — Ollama status, model info, chunk count |
| POST | `/api/upload` | Upload a single file (multipart) |
| POST | `/api/upload/batch` | Upload multiple files |
| GET | `/api/documents` | List indexed documents |
| DELETE | `/api/documents/{filename}` | Delete a document and its vectors |
| POST | `/api/documents/reset` | Clear all documents and reset vector store |
| POST | `/api/chat` | Chat with the deep agent |
| POST | `/api/chat/stream` | SSE streaming chat |
| POST | `/api/phases/run` | Run a migration phase (mock or live) |
| GET | `/api/phases/results` | Get all phase results |
| DELETE | `/api/phases/results` | Clear phase results |
| POST | `/api/mock-data/generate` | Generate mock ECC system data |
| GET | `/api/mock-data/preview` | Preview mock system stats |
| GET | `/api/report/` | Generate consolidated report (runs all phases) |
| GET | `/api/report/markdown` | Get report as markdown |
| GET | `/api/langsmith-status` | LangSmith tracing configuration |

---

## License

This project is proprietary. All rights reserved.