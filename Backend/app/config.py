"""Application configuration — all settings come from env vars with sensible defaults."""
from __future__ import annotations

import os
import logging
from pathlib import Path
from functools import lru_cache

# ── Load .env FIRST, before any LangChain import ───────────────────────────
# This ensures LANGSMITH_* vars are set before langchain initializes its tracer.
from dotenv import load_dotenv
load_dotenv()

# LangChain 1.x checks LANGCHAIN_TRACING_V2 as a fallback to enable tracing.
# The LANGSMITH_* vars are the new names, but LangChain still reads the old one.
if os.getenv("LANGSMITH_TRACING", "").lower() in ("true", "1", "yes"):
    os.environ["LANGCHAIN_TRACING_V2"] = "true"

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = Path(os.environ.get("S4RUSH_UPLOAD_DIR", str(BASE_DIR / "uploads")))
VECTOR_STORE_DIR = Path(os.environ.get("S4RUSH_VECTOR_DIR", str(BASE_DIR / "vector_store_data")))

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_LLM_MODEL = os.environ.get("OLLAMA_LLM_MODEL", "glm-5.2:cloud")

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
TOP_K_RESULTS = 5

ALLOWED_EXTENSIONS = {".pdf", ".csv", ".xlsx", ".xls", ".docx", ".doc", ".txt", ".md"}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("s4rush")


@lru_cache
def get_llm_model() -> str:
    """Resolve the LLM model, honouring OLLAMA_LLM_MODEL env var."""
    return OLLAMA_LLM_MODEL


def ensure_dirs():
    """Create required directories if they don't exist."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)