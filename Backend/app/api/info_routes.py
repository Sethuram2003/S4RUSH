"""Document + health routes — list, delete, reset indexed documents; health check."""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException
import requests

from app.api.schemas import DocumentInfo, VectorStoreInfo, HealthResponse
from app.config import OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL, OLLAMA_LLM_MODEL, UPLOAD_DIR
from app.services.vector_store import get_vector_store
import os

router = APIRouter(tags=["info"])


@router.get("/documents", response_model=VectorStoreInfo)
async def list_documents():
    """List all documents that have been uploaded and indexed in the vector store."""
    vs = get_vector_store()
    total = vs.index_size()

    doc_counter = Counter()
    if vs.has_index():
        try:
            for doc in vs._store.docstore._dict.values():
                source = doc.metadata.get("source", "unknown")
                doc_counter[source] += 1
        except Exception:
            pass

    documents = [
        DocumentInfo(
            filename=name,
            file_type=name.rsplit(".", 1)[-1] if "." in name else "unknown",
            chunk_count=count,
        )
        for name, count in sorted(doc_counter.items())
    ]

    return VectorStoreInfo(total_chunks=total, documents=documents)


@router.delete("/documents/{filename:path}")
async def delete_document(filename: str):
    """Delete a document and all its chunks from the vector store.

    Also removes the file from the uploads directory on disk.
    """
    vs = get_vector_store()
    deleted = vs.delete_by_source(filename)
    if deleted == 0:
        raise HTTPException(status_code=404, detail=f"Document '{filename}' not found in vector store")

    # Also remove from disk
    file_path = UPLOAD_DIR / filename
    if file_path.exists():
        file_path.unlink()

    return {"message": f"Deleted '{filename}' ({deleted} chunks removed)", "chunks_deleted": deleted}


@router.post("/documents/reset")
async def reset_all_documents():
    """Reset the entire vector store — deletes all documents and chunks.

    Also clears the uploads directory. Use this to start fresh before uploading new documents.
    """
    vs = get_vector_store()
    cleared = vs.reset()

    # Clear uploads directory
    if UPLOAD_DIR.exists():
        for item in UPLOAD_DIR.iterdir():
            if item.is_file():
                item.unlink()
            elif item.is_dir():
                import shutil
                shutil.rmtree(item)

    return {"message": f"Vector store reset — cleared {cleared} chunks", "chunks_cleared": cleared}


@router.get("/health", response_model=HealthResponse)
async def health():
    """Check system health — Ollama connectivity, model availability, vector store status."""
    ollama_connected = False
    try:
        r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        if r.status_code == 200:
            ollama_connected = True
    except Exception:
        pass

    vs = get_vector_store()

    # Check LangSmith tracing status
    langsmith_enabled = os.getenv("LANGSMITH_TRACING", "").lower() in ("true", "1", "yes")
    langsmith_project = os.getenv("LANGSMITH_PROJECT", "")

    return HealthResponse(
        status="healthy" if ollama_connected else "degraded",
        ollama_connected=ollama_connected,
        model=OLLAMA_LLM_MODEL,
        embed_model=OLLAMA_EMBED_MODEL,
        vector_store_chunks=vs.index_size(),
    )


@router.get("/langsmith-status")
async def langsmith_status():
    """Check LangSmith tracing configuration and connection status."""
    return {
        "tracing_enabled": os.getenv("LANGSMITH_TRACING", "").lower() in ("true", "1", "yes"),
        "project": os.getenv("LANGSMITH_PROJECT", ""),
        "endpoint": os.getenv("LANGSMITH_ENDPOINT", ""),
        "api_key_set": bool(os.getenv("LANGSMITH_API_KEY")),
    }