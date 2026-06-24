"""Vector store manager — FAISS-backed, using Ollama nomic-embed-text embeddings.

Handles:
- Building/loading a FAISS index from the local disk
- Adding new documents (incremental)
- Similarity search for RAG
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import List

from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings

from app.config import OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL, VECTOR_STORE_DIR, TOP_K_RESULTS

logger = logging.getLogger("s4rush.vectorstore")

_INDEX_PATH = VECTOR_STORE_DIR / "s4rush_faiss"
_lock = threading.Lock()


def get_embeddings() -> OllamaEmbeddings:
    """Create Ollama embeddings client."""
    return OllamaEmbeddings(
        base_url=OLLAMA_BASE_URL,
        model=OLLAMA_EMBED_MODEL,
    )


class VectorStoreManager:
    """Thread-safe FAISS vector store manager."""

    def __init__(self):
        self._embeddings = get_embeddings()
        self._store: FAISS | None = None
        self._load()

    def _load(self):
        """Load existing index from disk, or start fresh."""
        if _INDEX_PATH.exists():
            try:
                self._store = FAISS.load_local(
                    str(_INDEX_PATH),
                    self._embeddings,
                    allow_dangerous_deserialization=True,
                )
                logger.info(f"Loaded FAISS index from {_INDEX_PATH} ({self.index_size()} chunks)")
            except Exception as e:
                logger.warning(f"Could not load FAISS index: {e}. Starting fresh.")
                self._store = None
        if self._store is None:
            logger.info("No existing FAISS index found. Will create on first add.")

    def add_documents(self, documents: List[Document]) -> int:
        """Add documents to the FAISS index and persist to disk.

        Returns: number of document chunks added.
        """
        if not documents:
            return 0

        with _lock:
            if self._store is None:
                self._store = FAISS.from_documents(documents, self._embeddings)
            else:
                self._store.add_documents(documents)

            self._save()
            count = len(documents)
            logger.info(f"Added {count} chunks to FAISS. Total: {self.index_size()}")
            return count

    def search(self, query: str, k: int = TOP_K_RESULTS) -> List[Document]:
        """Search the vector store for documents similar to the query."""
        if self._store is None:
            return []
        with _lock:
            results = self._store.similarity_search(query, k=k)
            return results

    def index_size(self) -> int:
        """Return the number of documents in the index."""
        if self._store is None:
            return 0
        try:
            return len(self._store.index_to_docstore_id)
        except Exception:
            return 0

    def _save(self):
        """Persist the FAISS index to disk."""
        if self._store is None:
            return
        VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)
        self._store.save_local(str(_INDEX_PATH))
        logger.info(f"Saved FAISS index to {_INDEX_PATH}")

    def has_index(self) -> bool:
        return self._store is not None

    def delete_by_source(self, source_name: str) -> int:
        """Delete all documents whose metadata 'source' matches the given name.

        Returns: number of chunks deleted.
        """
        if self._store is None:
            return 0

        with _lock:
            # FAISS doesn't support per-document deletion cleanly via the LangChain wrapper.
            # We rebuild: collect all docs that don't match the source, clear, re-add.
            ids_to_delete = []
            keep_docs: List[Document] = []

            for doc_id, doc in self._store.docstore._dict.items():
                if doc.metadata.get("source") == source_name:
                    ids_to_delete.append(doc_id)
                else:
                    keep_docs.append(doc)

            if not ids_to_delete:
                return 0

            # Rebuild the store from kept documents
            if keep_docs:
                self._store = FAISS.from_documents(keep_docs, self._embeddings)
            else:
                self._store = None

            self._save()
            deleted = len(ids_to_delete)
            logger.info(f"Deleted {deleted} chunks for source '{source_name}'. Remaining: {self.index_size()}")
            return deleted

    def reset(self) -> int:
        """Delete the entire vector store — clears all documents and the on-disk index.

        Returns: number of chunks that were in the store before reset.
        """
        with _lock:
            count = self.index_size()
            self._store = None

            # Remove on-disk index files
            for ext in (".faiss", ".pkl"):
                p = Path(str(_INDEX_PATH) + ext)
                if p.exists():
                    p.unlink()

            logger.info(f"Vector store reset — cleared {count} chunks")
            return count

    def get_sources(self) -> dict[str, int]:
        """Return a dict of {source_name: chunk_count} for all indexed documents."""
        if self._store is None:
            return {}
        sources: dict[str, int] = {}
        with _lock:
            for doc in self._store.docstore._dict.values():
                src = doc.metadata.get("source", "unknown")
                sources[src] = sources.get(src, 0) + 1
        return sources


# Module-level singleton — shared across requests
_manager: VectorStoreManager | None = None


def get_vector_store() -> VectorStoreManager:
    """Get the singleton VectorStoreManager instance."""
    global _manager
    if _manager is None:
        _manager = VectorStoreManager()
    return _manager