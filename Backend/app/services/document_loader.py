"""Document loader — parse uploaded files into LangChain Document objects.

Supports: PDF, CSV, Excel (.xlsx/.xls), Word (.docx/.doc), TXT, Markdown.
Each file is parsed into text, then split into chunks using RecursiveCharacterTextSplitter.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import CHUNK_SIZE, CHUNK_OVERLAP

logger = logging.getLogger("s4rush.loader")

_text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def _load_pdf(file_path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _load_csv(file_path: Path) -> str:
    import pandas as pd

    df = pd.read_csv(file_path)
    # Convert each row to a readable text block
    lines = []
    for _, row in df.iterrows():
        parts = [f"{col}: {val}" for col, val in row.items() if pd.notna(val)]
        lines.append(", ".join(parts))
    return "\n".join(lines)


def _load_excel(file_path: Path) -> str:
    import pandas as pd

    sheets = pd.read_excel(file_path, sheet_name=None)
    chunks = []
    for sheet_name, df in sheets.items():
        chunks.append(f"=== Sheet: {sheet_name} ===")
        for _, row in df.iterrows():
            parts = [f"{col}: {val}" for col, val in row.items() if pd.notna(val)]
            chunks.append(", ".join(parts))
    return "\n".join(chunks)


def _load_docx(file_path: Path) -> str:
    from docx import Document as DocxDocument

    doc = DocxDocument(str(file_path))
    return "\n\n".join(para.text for para in doc.paragraphs if para.text.strip())


def _load_text(file_path: Path) -> str:
    return file_path.read_text(encoding="utf-8", errors="replace")


_LOADER_MAP = {
    ".pdf": _load_pdf,
    ".csv": _load_csv,
    ".xlsx": _load_excel,
    ".xls": _load_excel,
    ".docx": _load_docx,
    ".doc": _load_docx,
    ".txt": _load_text,
    ".md": _load_text,
}


def load_and_split(file_path: Path, source_name: str | None = None) -> List[Document]:
    """Load a file, extract text, split into chunks, return LangChain Documents.

    Args:
        file_path: Path to the file on disk.
        source_name: Display name for metadata (defaults to filename).

    Returns:
        List of Document objects with content + metadata (source, chunk_index).
    """
    file_path = Path(file_path)
    ext = file_path.suffix.lower()
    source_name = source_name or file_path.name

    if ext not in _LOADER_MAP:
        raise ValueError(f"Unsupported file type: {ext}. Allowed: {', '.join(_LOADER_MAP.keys())}")

    loader = _LOADER_MAP[ext]
    logger.info(f"Parsing {source_name} ({ext})...")

    try:
        text = loader(file_path)
    except Exception as e:
        logger.error(f"Failed to parse {source_name}: {e}")
        raise

    if not text.strip():
        logger.warning(f"No text extracted from {source_name}")
        return []

    chunks = _text_splitter.split_text(text)
    documents = [
        Document(
            page_content=chunk,
            metadata={
                "source": source_name,
                "file_type": ext.lstrip("."),
                "chunk_index": i,
            },
        )
        for i, chunk in enumerate(chunks)
    ]
    logger.info(f"Split {source_name} into {len(documents)} chunks")
    return documents