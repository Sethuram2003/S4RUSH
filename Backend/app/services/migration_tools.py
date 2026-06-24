"""Migration tools — RAG search + mock data access, shared by all agents/subagents."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from langchain_core.tools import tool

from app.services.vector_store import get_vector_store
from app.services.mock_data import generate_mock_ecc_system

logger = logging.getLogger("s4rush.tools")


@tool
def search_documents(query: str) -> str:
    """Search through all uploaded client documents for information relevant to the query.

    Use this to find details about the client's ECC system, custom ABAP code, process
    documentation, data models, simplification items, or any other uploaded content.

    Args:
        query: What to search for (e.g. "custom ABAP reports using BSEG table")

    Returns:
        Relevant excerpts from uploaded documents, with source filenames.
    """
    vs = get_vector_store()
    if not vs.has_index():
        return "No documents have been uploaded yet. Use get_ecc_system_data to access mock data, or ask the client to upload documents."

    results = vs.search(query, k=5)
    if not results:
        return f"No relevant documents found for query: '{query}'"

    blocks = []
    for doc in results:
        source = doc.metadata.get("source", "unknown")
        blocks.append(f"[Source: {source}]\n{doc.page_content}")
    return "\n\n---\n\n".join(blocks)


@tool
def get_ecc_system_data() -> str:
    """Get the mock ECC system inventory including ABAP objects, enhancements, interfaces, forms,
    simplification list, and data model. Use this when you need to analyze the client's ECC system
    and no specific documents have been uploaded, or as a supplement to uploaded docs.

    Returns:
        JSON string with the complete mock ECC system inventory.
    """
    system = generate_mock_ecc_system()
    # Don't include source code (too long) — just metadata
    summary = {
        "system_id": system["system_id"],
        "stats": system["stats"],
        "abap_objects": [
            {
                "object_name": o["object_name"],
                "object_type": o["object_type"],
                "module": o["module"],
                "uses_deprecated_tables": o["uses_deprecated_tables"],
                "deprecated_table_refs": o["deprecated_table_refs"],
                "deprecated_fm_refs": o["deprecated_fm_refs"],
                "usage_frequency": o["usage_frequency"],
                "lines_of_code": o["lines_of_code"],
            }
            for o in system["abap_objects"]
        ],
        "enhancements": system["enhancements"],
        "interfaces": system["interfaces"],
        "forms": system["forms"],
        "simplification_list": system["simplification_list"],
        "data_model": {
            table: {"description": info["description"], "s4hana_status": info["s4hana_status"]}
            for table, info in system["data_model"].items()
        },
        "process_docs": system["process_docs"],
    }
    return json.dumps(summary, indent=2)


@tool
def get_abap_source_code(object_name: str) -> str:
    """Get the ABAP source code for a specific custom object by name.

    Use this when you need to analyze specific ABAP code for remediation.

    Args:
        object_name: The name of the ABAP object (e.g. "ZFI_AR_AGING")

    Returns:
        The ABAP source code for the object, or a not-found message.
    """
    system = generate_mock_ecc_system()
    for obj in system["abap_objects"]:
        if obj["object_name"].upper() == object_name.upper():
            return f"Source code for {object_name}:\n\n{obj['source_code']}"
    return f"ABAP object '{object_name}' not found in the system inventory."