"""Phase routes — run migration analysis phases and retrieve results."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.schemas import PhaseRequest, PhaseResult
from app.services.phase_service import run_phase, get_phase_result, get_all_results, clear_results

router = APIRouter(prefix="/phases", tags=["phases"])

VALID_PHASES = ["fit_gap", "code_remediation", "ricef", "data_mapping"]
VALID_MODULES = ["FI", "MM", "SD", "PP", "HR", "CO", None]


@router.post("/run", response_model=PhaseResult)
async def run_migration_phase(request: PhaseRequest):
    """Run a migration analysis phase.

    Phases:
    - fit_gap: Compare ECC processes vs S/4HANA standard
    - code_remediation: Identify deprecated ABAP objects and replacements
    - ricef: Classify custom objects as keep/modify/retire
    - data_mapping: Map ECC source fields to S/4HANA target fields

    Set use_mock_data=true for instant deterministic analysis (no LLM needed).
    Set use_mock_data=false to invoke the deep agent (requires Ollama).
    """
    if request.phase.value not in VALID_PHASES:
        raise HTTPException(status_code=400, detail=f"Invalid phase. Valid: {VALID_PHASES}")

    if request.module and request.module.upper() not in [m for m in VALID_MODULES if m]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid module. Valid: {[m for m in VALID_MODULES if m]}",
        )

    result = run_phase(
        phase=request.phase.value,
        module=request.module.upper() if request.module else None,
        use_mock=request.use_mock_data,
    )
    return result


@router.get("/results", response_model=dict)
async def get_all_phase_results():
    """Get all stored phase results."""
    return get_all_results()


@router.get("/results/{phase}", response_model=PhaseResult)
async def get_phase(phase: str, module: str | None = None):
    """Get the result of a previously run phase."""
    result = get_phase_result(phase, module)
    if result is None:
        raise HTTPException(status_code=404, detail=f"No result found for phase '{phase}' (module={module})")
    return result


@router.delete("/results")
async def clear_all_results():
    """Clear all stored phase results."""
    clear_results()
    return {"message": "All results cleared"}