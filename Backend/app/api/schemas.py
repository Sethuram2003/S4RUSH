"""Pydantic schemas for all migration phases and API request/response models."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────────

class PhaseType(str, Enum):
    FIT_GAP = "fit_gap"
    CODE_REMEDIATION = "code_remediation"
    RICEF = "ricef"
    DATA_MAPPING = "data_mapping"


class PhaseStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RICEFDecision(str, Enum):
    KEEP = "keep"
    MODIFY = "modify"
    RETIRE = "retire"


# ── Fit-Gap Analysis ──────────────────────────────────────────────────────

class GapItem(BaseModel):
    process: str
    ecc_as_is: str
    s4hana_to_be: str
    gap_type: str = Field(description="covered | configuration | custom_development")
    estimated_effort: str = Field(description="e.g. '2 weeks', '1 sprint'")
    recommendation: str


class FitGapReport(BaseModel):
    module: str
    gaps: list[GapItem]
    coverage_summary: str = Field(description="e.g. '60% covered, 25% config, 15% custom'")
    estimated_total_effort: str


# ── Code Remediation ───────────────────────────────────────────────────────

class CodeIssue(BaseModel):
    object_name: str
    issue_type: str = Field(description="deprecated_table | obsolete_fm | user_exit | obsolete_ui")
    affected_object: str = Field(description="e.g. BSEG, SD_SALES_DOCUMENT_READ")
    s4hana_replacement: str
    remediation_steps: str
    effort_estimate: str


class CodeRemediationReport(BaseModel):
    objects_analyzed: int
    issues_found: list[CodeIssue]
    remediation_summary: str


# ── RICEF Classification ───────────────────────────────────────────────────

class RICEFItem(BaseModel):
    object_name: str
    object_type: str = Field(description="Report | Interface | Conversion | Enhancement | Form")
    decision: RICEFDecision
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    estimated_effort: str = Field(default="", description="effort if modify")


class RICEFReport(BaseModel):
    total_objects: int
    items: list[RICEFItem]
    summary: dict[str, int] = Field(description="{'keep': N, 'modify': N, 'retire': N}")


# ── Data Migration Mapping ─────────────────────────────────────────────────

class FieldMapping(BaseModel):
    source_table: str
    source_field: str
    target_table: str
    target_field: str
    mapping_type: str = Field(description="direct | transformation | new_field | deprecated")
    transformation_logic: str = Field(default="")
    notes: str = Field(default="")


class DataMappingReport(BaseModel):
    source_tables: list[str]
    target_tables: list[str]
    mappings: list[FieldMapping]
    coverage: str = Field(description="e.g. '85% auto-mapped, 15% needs manual review'")


# ── Phase Execution ────────────────────────────────────────────────────────

class PhaseRequest(BaseModel):
    phase: PhaseType
    module: Optional[str] = Field(default=None, description="e.g. 'FI', 'MM'. If None, runs all modules.")
    use_mock_data: bool = True


class PhaseResult(BaseModel):
    phase: PhaseType
    status: PhaseStatus
    module: Optional[str] = None
    result: Optional[Any] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


# ── Existing schemas (from v1) ────────────────────────────────────────────

class ChatRequest(BaseModel):
    query: str
    session_id: str | None = "default"


class ChatResponse(BaseModel):
    answer: str
    session_id: str
    sources: list[str] = []


class UploadResponse(BaseModel):
    filename: str
    chunks_indexed: int
    message: str


class DocumentInfo(BaseModel):
    filename: str
    file_type: str
    chunk_count: int


class VectorStoreInfo(BaseModel):
    total_chunks: int
    documents: list[DocumentInfo] = []


class HealthResponse(BaseModel):
    status: str
    ollama_connected: bool
    model: str
    embed_model: str
    vector_store_chunks: int


class MockDataResponse(BaseModel):
    message: str
    files_generated: int
    chunks_indexed: int
    system_stats: dict[str, int]