"""Report service — consolidates all migration phase results into a professional report.

The report is structured like what a senior SAP migration consultant with 15+ years of
experience would deliver to a client. It includes:
- Executive Summary
- System Landscape Overview
- Fit-Gap Analysis (per module)
- ABAP Code Remediation Assessment
- RICEF Classification Summary
- Data Migration Mapping Assessment
- Risk Assessment
- Effort Estimate & Timeline
- Recommendations
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional

from app.services.phase_service import get_all_results, run_phase
from app.services.mock_data import generate_mock_ecc_system

logger = logging.getLogger("s4rush.report")


def _run_all_phases_if_needed(module: Optional[str] = None) -> dict[str, Any]:
    """Run all 4 phases in mock mode if results don't exist yet, then return all results."""
    phases = ["fit_gap", "code_remediation", "ricef", "data_mapping"]
    for phase in phases:
        key = f"{phase}:{module or 'all'}"
        results = get_all_results()
        if key not in results or results[key].get("status") != "completed":
            run_phase(phase, module, use_mock=True)

    return get_all_results()


def _count_by_key(items: list, key: str, value: str) -> int:
    return sum(1 for i in items if i.get(key) == value)


def _build_executive_summary(results: dict, system_stats: dict) -> dict[str, Any]:
    """Build the executive summary section."""
    fit_gap = results.get("fit_gap:all", {}).get("result", {})
    code_rem = results.get("code_remediation:all", {}).get("result", {})
    ricef = results.get("ricef:all", {}).get("result", {})
    data_map = results.get("data_mapping:all", {}).get("result", {})

    total_gaps = len(fit_gap.get("gaps", []))
    custom_dev_gaps = _count_by_key(fit_gap.get("gaps", []), "gap_type", "custom_development")
    config_gaps = _count_by_key(fit_gap.get("gaps", []), "gap_type", "configuration")
    covered = _count_by_key(fit_gap.get("gaps", []), "gap_type", "covered")

    total_issues = len(code_rem.get("issues_found", []))
    dep_tables = _count_by_key(code_rem.get("issues_found", []), "issue_type", "deprecated_table")
    obs_fms = _count_by_key(code_rem.get("issues_found", []), "issue_type", "obsolete_fm")
    user_exits = _count_by_key(code_rem.get("issues_found", []), "issue_type", "user_exit")

    ricef_summary = ricef.get("summary", {})
    keep = ricef_summary.get("keep", 0)
    modify = ricef_summary.get("modify", 0)
    retire = ricef_summary.get("retire", 0)

    total_mappings = len(data_map.get("mappings", []))

    # Risk assessment
    risk_level = "HIGH"
    risk_factors = []
    if dep_tables > 20:
        risk_factors.append(f"{dep_tables} deprecated table references require code remediation")
        risk_level = "HIGH"
    if custom_dev_gaps > 3:
        risk_factors.append(f"{custom_dev_gaps} processes require custom development in S/4HANA")
    if modify > 20:
        risk_factors.append(f"{modify} custom objects need modification before migration")
    if retire < 5:
        risk_factors.append("Low retirement rate — most custom objects are still in active use")
    if not risk_factors:
        risk_level = "MEDIUM"

    # Effort estimate (rough)
    total_weeks = 0
    for gap in fit_gap.get("gaps", []):
        effort = gap.get("estimated_effort", "")
        if "week" in effort:
            try:
                total_weeks += int(effort.split()[0])
            except (ValueError, IndexError):
                pass
    # Add remediation effort
    total_weeks += dep_tables * 0.5  # ~3.5 days per deprecated table ref
    total_weeks += obs_fms * 0.3  # ~1.5 days per obsolete FM
    total_weeks += user_exits * 0.7  # ~3.5 days per user-exit migration
    total_weeks += modify * 0.4  # ~2 days per object to modify

    return {
        "system_landscape": f"ECC 6.0 system with {system_stats.get('total_abap_objects', 0)} custom ABAP objects, "
                            f"{system_stats.get('total_enhancements', 0)} enhancements, "
                            f"{system_stats.get('total_interfaces', 0)} interfaces, "
                            f"{system_stats.get('total_forms', 0)} forms",
        "gaps_identified": total_gaps,
        "gap_breakdown": {
            "covered_out_of_box": covered,
            "require_configuration": config_gaps,
            "require_custom_development": custom_dev_gaps,
        },
        "code_issues_found": total_issues,
        "code_issue_breakdown": {
            "deprecated_tables": dep_tables,
            "obsolete_function_modules": obs_fms,
            "user_exits": user_exits,
        },
        "ricef_classification": {
            "keep": keep,
            "modify": modify,
            "retire": retire,
            "total": keep + modify + retire,
        },
        "data_mappings": total_mappings,
        "risk_level": risk_level,
        "risk_factors": risk_factors or ["Standard migration complexity expected"],
        "estimated_effort_weeks": round(total_weeks, 1),
        "estimated_timeline_months": round(total_weeks / 4, 1),
    }


def _build_fit_gap_section(results: dict) -> dict[str, Any]:
    """Build the Fit-Gap analysis section."""
    fit_gap = results.get("fit_gap:all", {}).get("result", {})
    gaps = fit_gap.get("gaps", [])

    # Group by module
    by_module: dict[str, list] = {}
    for gap in gaps:
        # Extract module from process name
        proc = gap.get("process", "")
        module = proc.split()[0] if proc else "GEN"
        by_module.setdefault(module, []).append(gap)

    module_summaries = []
    for mod, mod_gaps in by_module.items():
        module_summaries.append({
            "module": mod,
            "gap_count": len(mod_gaps),
            "custom_dev": _count_by_key(mod_gaps, "gap_type", "custom_development"),
            "configuration": _count_by_key(mod_gaps, "gap_type", "configuration"),
            "covered": _count_by_key(mod_gaps, "gap_type", "covered"),
            "processes": [
                {
                    "process": g["process"],
                    "as_is": g["ecc_as_is"],
                    "to_be": g["s4hana_to_be"],
                    "classification": g["gap_type"],
                    "effort": g["estimated_effort"],
                    "recommendation": g["recommendation"],
                }
                for g in mod_gaps
            ],
        })

    return {
        "overview": fit_gap.get("coverage_summary", ""),
        "total_effort": fit_gap.get("estimated_total_effort", ""),
        "module_summaries": module_summaries,
    }


def _build_code_remediation_section(results: dict) -> dict[str, Any]:
    """Build the ABAP code remediation section."""
    code_rem = results.get("code_remediation:all", {}).get("result", {})
    issues = code_rem.get("issues_found", [])

    # Group by issue type
    by_type: dict[str, list] = {}
    for issue in issues:
        by_type.setdefault(issue["issue_type"], []).append(issue)

    type_summaries = []
    for issue_type, type_issues in by_type.items():
        type_summaries.append({
            "issue_type": issue_type.replace("_", " ").title(),
            "count": len(type_issues),
            "items": [
                {
                    "object": i["object_name"],
                    "affected": i["affected_object"],
                    "replacement": i["s4hana_replacement"],
                    "steps": i["remediation_steps"],
                    "effort": i["effort_estimate"],
                }
                for i in type_issues[:20]  # Cap at 20 per type for readability
            ],
        })

    return {
        "objects_analyzed": code_rem.get("objects_analyzed", 0),
        "total_issues": len(issues),
        "summary": code_rem.get("remediation_summary", ""),
        "by_issue_type": type_summaries,
    }


def _build_ricef_section(results: dict) -> dict[str, Any]:
    """Build the RICEF classification section."""
    ricef = results.get("ricef:all", {}).get("result", {})
    items = ricef.get("items", [])
    summary = ricef.get("summary", {})

    # Group by decision
    by_decision: dict[str, list] = {"keep": [], "modify": [], "retire": []}
    for item in items:
        decision = item.get("decision", "keep")
        if decision in by_decision:
            by_decision[decision].append({
                "object": item["object_name"],
                "type": item["object_type"],
                "confidence": item["confidence"],
                "reasoning": item["reasoning"],
                "effort": item.get("estimated_effort", ""),
            })

    return {
        "total_objects": ricef.get("total_objects", 0),
        "summary": summary,
        "keep": by_decision["keep"],
        "modify": by_decision["modify"],
        "retire": by_decision["retire"],
    }


def _build_data_mapping_section(results: dict) -> dict[str, Any]:
    """Build the data migration mapping section."""
    data_map = results.get("data_mapping:all", {}).get("result", {})
    mappings = data_map.get("mappings", [])

    # Group by source table
    by_source: dict[str, list] = {}
    for m in mappings:
        by_source.setdefault(m["source_table"], []).append({
            "source_field": m["source_field"],
            "target_table": m["target_table"],
            "target_field": m["target_field"],
            "mapping_type": m["mapping_type"],
            "transformation": m.get("transformation_logic", ""),
            "notes": m.get("notes", ""),
        })

    return {
        "coverage": data_map.get("coverage", ""),
        "source_tables": data_map.get("source_tables", []),
        "target_tables": data_map.get("target_tables", []),
        "by_source_table": [
            {"table": table, "field_count": len(fields), "mappings": fields}
            for table, fields in sorted(by_source.items())
        ],
    }


def _build_recommendations(exec_summary: dict, fit_gap: dict, code_rem: dict, ricef: dict, data_map: dict) -> list[str]:
    """Build the actionable recommendations section."""
    recs = []

    # Code remediation priorities
    dep_tables = exec_summary["code_issue_breakdown"]["deprecated_tables"]
    if dep_tables > 0:
        recs.append(
            f"PRIORITY 1 — Code Remediation: {dep_tables} deprecated table references detected. "
            f"Initiate ABAP remediation sprint focusing on BSEG→ACDOCA migration (the Universal Journal "
            f"consolidation is the single highest-impact change). Allocate 2-3 days per affected object."
        )

    obs_fms = exec_summary["code_issue_breakdown"]["obsolete_function_modules"]
    if obs_fms > 0:
        recs.append(
            f"PRIORITY 2 — FM Replacement: {obs_fms} obsolete function modules identified. "
            f"Replace with S/4HANA CDS views or OData APIs. High-risk objects: SD_SALES_DOCUMENT_READ "
            f"(use I_SalesDocument), REUSE_ALV_GRID_DISPLAY (use CL_SALV_TABLE)."
        )

    user_exits = exec_summary["code_issue_breakdown"]["user_exits"]
    if user_exits > 0:
        recs.append(
            f"PRIORITY 3 — Enhancement Migration: {user_exits} user-exits require migration to BAdI "
            f"equivalents. This is a mandatory step — user-exits are not supported in S/4HANA. "
            f"Budget 3-5 days per enhancement including testing."
        )

    # RICEF recommendations
    modify_count = exec_summary["ricef_classification"]["modify"]
    retire_count = exec_summary["ricef_classification"]["retire"]
    if retire_count > 0:
        recs.append(
            f"PRIORITY 4 — Object Retirement: {retire_count} custom objects identified as retire candidates. "
            f"Validate retirement decisions with business process owners before decommissioning. "
            f"Retiring unused objects reduces future maintenance burden."
        )
    if modify_count > 0:
        recs.append(
            f"PRIORITY 5 — Object Modification: {modify_count} custom objects require remediation. "
            f"Sequence modifications by business criticality — start with FI module (highest S/4HANA impact), "
            f"then MM, SD, PP, HR, CO in that order."
        )

    # Data migration
    recs.append(
        f"PRIORITY 6 — Data Migration: {exec_summary['data_mappings']} field mappings generated. "
        f"Focus on CVI (Customer Vendor Integration) for KNA1/LFA1→BUT000 migration — this is a "
        f"prerequisite for all subsequent data migration steps. Validate mapping completeness with "
        f"data steward before execution."
    )

    # Risk
    if exec_summary["risk_level"] == "HIGH":
        recs.append(
            f"PRIORITY 7 — Risk Mitigation: Migration risk classified as HIGH. "
            f"Recommend a phased approach: (1) Sandbox migration with mock data, "
            f"(2) DEV environment migration with full regression testing, "
            f"(3) QAS environment with business user acceptance testing, "
            f"(4) PRD cutover with rollback plan."
        )

    # Timeline
    weeks = exec_summary.get("estimated_effort_weeks", 0)
    months = exec_summary.get("estimated_timeline_months", 0)
    recs.append(
        f"TIMELINE: Estimated effort is {weeks} weeks ({months} months). "
        f"Recommend a 3-wave delivery: Wave 1 (FI+CO — 40% of effort), "
        f"Wave 2 (MM+SD — 35% of effort), Wave 3 (PP+HR — 25% of effort)."
    )

    return recs


def generate_consolidated_report(module: Optional[str] = None) -> dict[str, Any]:
    """Generate a complete migration assessment report.

    This is the main entry point. It runs all 4 phases (if not already run),
    then assembles the results into a professional consultant-grade report.

    Args:
        module: If specified, run for a single module. If None, run for all modules.
    """
    logger.info(f"Generating consolidated report (module={module or 'all'})")

    # Run all phases if needed
    results = _run_all_phases_if_needed(module)
    system = generate_mock_ecc_system()
    system_stats = system["stats"]

    exec_summary = _build_executive_summary(results, system_stats)
    fit_gap = _build_fit_gap_section(results)
    code_rem = _build_code_remediation_section(results)
    ricef = _build_ricef_section(results)
    data_map = _build_data_mapping_section(results)
    recommendations = _build_recommendations(exec_summary, fit_gap, code_rem, ricef, data_map)

    report = {
        "report_id": f"S4RUSH-{int(time.time())}",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "system_id": system.get("system_id", "EC1"),
        "system_description": system.get("description", ""),
        "module_scope": module or "ALL (FI, MM, SD, PP, HR, CO)",
        "executive_summary": exec_summary,
        "fit_gap_analysis": fit_gap,
        "code_remediation": code_rem,
        "ricef_classification": ricef,
        "data_migration_mapping": data_map,
        "recommendations": recommendations,
        "system_stats": system_stats,
    }

    logger.info(f"Report generated: {len(recommendations)} recommendations, risk={exec_summary['risk_level']}")
    return report