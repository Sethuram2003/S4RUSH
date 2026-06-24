"""S4RUSH Backend — FastAPI application entrypoint.

Run: uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import ensure_dirs, logger
from app.api.upload_routes import router as upload_router
from app.api.chat_routes import router as chat_router
from app.api.info_routes import router as info_router
from app.api.phase_routes import router as phase_router
from app.api.mock_routes import router as mock_router
from app.api.report_routes import router as report_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create directories, pre-warm vector store and agents."""
    logger.info("S4RUSH Backend starting up...")
    ensure_dirs()

    # Pre-warm vector store (loads FAISS index if it exists)
    from app.services.vector_store import get_vector_store
    vs = get_vector_store()
    logger.info(f"Vector store ready — {vs.index_size()} chunks indexed")

    # Pre-warm deep agent (loads model on first call)
    try:
        from app.services.migration_agent import get_deep_agent
        get_deep_agent()
        logger.info("Deep agent orchestrator warmed up (4 subagents)")
    except Exception as e:
        logger.warning(f"Could not pre-warm deep agent: {e}. Will use mock mode for phases.")

    logger.info("S4RUSH Backend ready")
    yield
    logger.info("S4RUSH Backend shutting down...")


app = FastAPI(
    title="S4RUSH Backend",
    description="AI-Accelerated ECC-to-S/4HANA Migration Platform",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:3001", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(upload_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(info_router, prefix="/api")
app.include_router(phase_router, prefix="/api")
app.include_router(mock_router, prefix="/api")
app.include_router(report_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "name": "S4RUSH Backend",
        "version": "0.2.0",
        "docs": "/docs",
        "endpoints": {
            "upload": "POST /api/upload",
            "upload_batch": "POST /api/upload/batch",
            "chat": "POST /api/chat",
            "chat_stream": "POST /api/chat/stream",
            "documents": "GET /api/documents",
            "health": "GET /api/health",
            "run_phase": "POST /api/phases/run",
            "phase_results": "GET /api/phases/results",
            "generate_mock_data": "POST /api/mock-data/generate",
            "preview_mock_data": "GET /api/mock-data/preview",
            "delete_document": "DELETE /api/documents/{filename}",
            "reset_documents": "POST /api/documents/reset",
            "report": "GET /api/report/",
        },
    }