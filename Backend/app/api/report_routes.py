"""Report routes — consolidated migration assessment report."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services.report_service import generate_consolidated_report

router = APIRouter(prefix="/report", tags=["report"])


@router.get("/")
async def get_report(module: str | None = Query(default=None, description="Module filter (FI, MM, SD, PP, HR, CO)")):
    """Generate a complete migration assessment report.

    This endpoint runs all 4 migration phases (if not already cached) and assembles
    the results into a professional consultant-grade report with:
    - Executive Summary
    - Fit-Gap Analysis
    - Code Remediation Assessment
    - RICEF Classification
    - Data Migration Mapping
    - Risk Assessment
    - Recommendations with priorities and timeline
    """
    try:
        report = generate_consolidated_report(module)
        return report
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate report: {e}")