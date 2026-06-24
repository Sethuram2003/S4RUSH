"""Mock data routes — generate mock ECC system data and load it into the vector store."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.schemas import MockDataResponse
from app.config import UPLOAD_DIR, logger
from app.services.mock_data import save_mock_data, generate_mock_ecc_system
from app.services.document_loader import load_and_split
from app.services.vector_store import get_vector_store

router = APIRouter(tags=["mock-data"])


@router.post("/mock-data/generate", response_model=MockDataResponse)
async def generate_mock_data_endpoint():
    """Generate mock ECC system data, save as files, parse, and load into the vector store.

    This creates a realistic ECC system inventory (ABAP objects, enhancements, interfaces,
    forms, process docs, simplification list, data model) and vectorizes it so the agent
    can search over it via RAG.

    Use this for testing and validation without real client data.
    """
    mock_dir = UPLOAD_DIR / "mock_data"
    mock_dir.mkdir(parents=True, exist_ok=True)

    # Generate and save files
    files = save_mock_data(mock_dir)
    logger.info(f"Generated {len(files)} mock data files in {mock_dir}")

    # Vectorize each file
    vs = get_vector_store()
    total_chunks = 0
    system = generate_mock_ecc_system()

    for file_id, file_path in files.items():
        path = Path(file_path)
        try:
            documents = load_and_split(path, source_name=f"mock:{path.name}")
            if documents:
                vs.add_documents(documents)
                total_chunks += len(documents)
        except Exception as e:
            logger.error(f"Failed to vectorize {file_path}: {e}")

    stats = system["stats"]
    logger.info(f"Mock data generated: {len(files)} files, {total_chunks} chunks indexed")

    return MockDataResponse(
        message=f"Generated {len(files)} mock data files and indexed {total_chunks} chunks.",
        files_generated=len(files),
        chunks_indexed=total_chunks,
        system_stats=stats,
    )


@router.get("/mock-data/preview")
async def preview_mock_data():
    """Preview the mock ECC system inventory without vectorizing it."""
    system = generate_mock_ecc_system()
    # Remove source code (too large for a preview)
    system.pop("abap_objects", None)
    # Re-add with metadata only
    system["abap_objects"] = [
        {
            "object_name": o["object_name"],
            "object_type": o["object_type"],
            "module": o["module"],
            "uses_deprecated_tables": o["uses_deprecated_tables"],
            "usage_frequency": o["usage_frequency"],
        }
        for o in generate_mock_ecc_system()["abap_objects"]
    ]
    return system