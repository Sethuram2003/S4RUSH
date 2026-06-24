"""Upload routes — accept files, parse, vectorize, add to FAISS index."""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.config import UPLOAD_DIR, ALLOWED_EXTENSIONS, logger
from app.api.schemas import UploadResponse
from app.services.document_loader import load_and_split
from app.services.vector_store import get_vector_store

router = APIRouter(tags=["upload"])


@router.post("/upload", response_model=UploadResponse)
async def upload_and_vectorize(file: UploadFile = File(...)):
    """Upload a document, parse it, split into chunks, and add to the FAISS vector store.

    Supported formats: PDF, CSV, Excel (.xlsx/.xls), Word (.docx/.doc), TXT, Markdown.

    The file is saved to disk, parsed into text, chunked, embedded with Ollama
    nomic-embed-text, and added to the FAISS index. The agent can immediately
    search over it via the RAG tool.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Save file to disk
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename).name  # strip any path traversal
    dest_path = UPLOAD_DIR / safe_name

    try:
        with open(dest_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        logger.info(f"Saved uploaded file: {dest_path} ({dest_path.stat().st_size} bytes)")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")

    # Parse + chunk
    try:
        documents = load_and_split(dest_path, source_name=safe_name)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {e}")

    if not documents:
        return UploadResponse(
            filename=safe_name,
            chunks_indexed=0,
            message="File parsed but no text content was extracted.",
        )

    # Add to vector store
    try:
        vs = get_vector_store()
        count = vs.add_documents(documents)
    except Exception as e:
        logger.error(f"Vector store error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to index document: {e}")

    return UploadResponse(
        filename=safe_name,
        chunks_indexed=count,
        message=f"Successfully parsed and indexed {count} chunks from '{safe_name}'.",
    )


@router.post("/upload/batch", response_model=list[UploadResponse])
async def upload_batch(files: list[UploadFile] = File(...)):
    """Upload multiple files at once. Each is parsed and vectorized independently."""
    results = []
    for f in files:
        try:
            # Reuse single-file logic
            result = await upload_and_vectorize(file=f)
            results.append(result)
        except HTTPException as e:
            results.append(UploadResponse(
                filename=f.filename or "unknown",
                chunks_indexed=0,
                message=f"Failed: {e.detail}",
            ))
    return results