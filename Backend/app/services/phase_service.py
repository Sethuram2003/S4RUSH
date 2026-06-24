"""Phase execution service — runs migration phases via the deep agent and tracks results.

For each phase (fit_gap, code_remediation, ricef, data_mapping):
1. Builds a phase-specific prompt
2. Invokes the deep agent (which delegates to the right subagent)
3. Extracts structured JSON from the agent's response
4. Falls back to deterministic mock analysis if the LLM is unavailable

All results are stored in-memory (phase_results dict) and can be retrieved via API.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Optional

from langchain_core.messages import HumanMessage, AIMessage
from pydantic import ValidationError

from app.api.schemas import FitGapReport, CodeRemediationReport, RICEFReport, DataMappingReport
from app.services.mock_data import generate_mock_ecc_system
from app.services.migration_agent import get_deep_agent

logger = logging.getLogger("s4rush.phases")

# In-memory results store (persisted for the session)
_phase_results: dict[str, dict[str, Any]] = {}

# Pydantic model per phase for validation
_PHASE_MODELS = {
    "fit_gap": FitGapReport,
    "code_remediation": CodeRemediationReport,
    "ricef": RICEFReport,
    "data_mapping": DataMappingReport,
}

MAX_RETRIES = 3


def _get_key(phase: str, module: Optional[str]) -> str:
    return f"{phase}:{module or 'all'}"


def _extract_json(text: str) -> dict | None:
    """Try to extract a JSON object from the agent's text response."""
    # Try direct parse first
    try:
        return json.loads(text)
    except Exception:
        pass

    # Try stripping markdown code fences
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except Exception:
            pass

    # Try finding first { to last }
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        try:
            return json.loads(text[first:last + 1])
        except Exception:
            pass

    return None


# ── Phase prompts ──────────────────────────────────────────────────────────

def _build_phase_prompt(phase: str, module: Optional[str]) -> str:
    """Build the delegation prompt for the orchestrator.

    Emphasizes that the response MUST be a valid JSON object with NO markdown,
    NO prose, NO tables — just the JSON. This is critical because the frontend
    parses specific fields (gaps, issues_found, items, mappings) from the result.
    """
    module_str = f" for module {module}" if module else " across all modules (FI, MM, SD, PP, HR, CO)"

    json_instruction = (
        " CRITICAL: Return ONLY a valid JSON object. Do NOT wrap it in markdown code fences. "
        "Do NOT include any prose, explanations, or tables before or after the JSON. "
        "The JSON must start with { and end with }. The frontend parses this JSON directly."
    )

    prompts = {
        "fit_gap": f"Perform a Fit-Gap analysis{module_str}. Delegate to the fit_gap_specialist subagent. "
                   f"Compare ECC As-Is processes against S/4HANA standard functionality. "
                   f"The response MUST be a JSON object with these exact fields: "
                   f'"module", "gaps" (array of objects with: process, ecc_as_is, s4hana_to_be, '
                   f'gap_type [covered|configuration|custom_development], estimated_effort, recommendation), '
                   f'"coverage_summary", "estimated_total_effort".'
                   f"{json_instruction}",
        "code_remediation": f"Perform ABAP code remediation analysis{module_str}. Delegate to the code_remediation_specialist subagent. "
                             f"Identify all deprecated tables, obsolete function modules, and user-exits in custom ABAP code. "
                             f"The response MUST be a JSON object with these exact fields: "
                             f'"objects_analyzed" (number), "issues_found" (array of objects with: object_name, '
                             f'issue_type [deprecated_table|obsolete_fm|user_exit|obsolete_ui], affected_object, '
                             f's4hana_replacement, remediation_steps, effort_estimate), "remediation_summary".'
                             f"{json_instruction}",
        "ricef": f"Perform RICEF classification{module_str}. Delegate to the ricef_classifier subagent. "
                 f"Classify all custom objects as keep, modify, or retire with confidence scores. "
                 f"The response MUST be a JSON object with these exact fields: "
                 f'"total_objects" (number), "items" (array of objects with: object_name, object_type, '
                 f'decision [keep|modify|retire], confidence [0.0-1.0], reasoning, estimated_effort), '
                 f'"summary" (object with keep, modify, retire counts).'
                 f"{json_instruction}",
        "data_mapping": f"Perform data migration field mapping{module_str}. Delegate to the data_mapping_specialist subagent. "
                        f"Map ECC source table fields to S/4HANA target table fields. "
                        f"The response MUST be a JSON object with these exact fields: "
                        f'"source_tables" (array), "target_tables" (array), "mappings" (array of objects with: '
                        f'source_table, source_field, target_table, target_field, mapping_type '
                        f'[direct|transformation|new_field|deprecated], transformation_logic, notes), "coverage".'
                        f"{json_instruction}",
    }
    return prompts.get(phase, f"Run migration phase: {phase}{json_instruction}")


# ── Deterministic fallback (when LLM is unavailable) ───────────────────────

def _mock_fit_gap(system: dict, module: Optional[str]) -> dict:
    """Generate a deterministic fit-gap report from mock ECC data.

    Parses the GAP SUMMARY section from each module's process documentation
    to produce structured gap items. Each gap is classified as:
    - covered: S/4HANA handles it out-of-box, no code change needed
    - configuration: requires S/4HANA configuration (no code rewrite)
    - custom_development: requires rewriting custom ABAP code
    """
    import re

    modules_to_analyze = [module] if module else list(system["process_docs"].keys())
    all_gaps = []
    coverage_parts = []

    # Gap type inference based on keywords in the gap description
    def _classify_gap(desc: str) -> str:
        desc_lower = desc.lower()
        if "covered" in desc_lower or "no change" in desc_lower or "unchanged" in desc_lower:
            return "covered"
        if "no deprecated" in desc_lower or "no user-exits" in desc_lower or "no code change" in desc_lower:
            return "covered"
        if "lowest migration" in desc_lower or "compatible" in desc_lower:
            return "covered"
        if "configuration" in desc_lower or "mandatory configuration" in desc_lower:
            return "configuration"
        if "rewrite" in desc_lower or "complete rewrite" in desc_lower or "needs rewrite" in desc_lower:
            return "custom_development"
        if "migration" in desc_lower or "migrate" in desc_lower:
            return "configuration"
        if "update" in desc_lower:
            return "configuration"
        return "custom_development"

    def _estimate_effort(desc: str, gap_type: str) -> str:
        if gap_type == "covered":
            return "0 weeks"
        if "rewrite" in desc.lower():
            return "2 weeks"
        if "migration" in desc.lower() or "migrate" in desc.lower():
            return "3 weeks"
        if "update" in desc.lower():
            return "1 week"
        if "configuration" in desc.lower():
            return "2 weeks"
        return "1 week"

    for mod in modules_to_analyze:
        process_text = system["process_docs"].get(mod, "")

        # Parse GAP SUMMARY lines from the process doc
        # Format: "- <description>: <detail>"
        gap_section = False
        mod_gaps = []
        for line in process_text.split("\n"):
            if "GAP SUMMARY" in line:
                gap_section = True
                continue
            if gap_section:
                # Stop at empty line or end of section
                if line.strip() and not line.startswith("-"):
                    gap_section = False
                    continue
                if line.startswith("- "):
                    gap_desc = line[2:].strip()
                    if not gap_desc:
                        continue

                    # Split on first colon to get process name and detail
                    if ":" in gap_desc:
                        parts = gap_desc.split(":", 1)
                        process_name = parts[0].strip()
                        detail = parts[1].strip()
                    else:
                        process_name = gap_desc
                        detail = ""

                    gap_type = _classify_gap(gap_desc)
                    effort = _estimate_effort(gap_desc, gap_type)

                    # Build the gap item
                    mod_gaps.append({
                        "process": f"{mod} — {process_name}",
                        "ecc_as_is": process_name,
                        "s4hana_to_be": detail if detail else "S/4HANA standard functionality",
                        "gap_type": gap_type,
                        "estimated_effort": effort,
                        "recommendation": detail if detail else f"Review {process_name} for S/4HANA compatibility",
                    })

        # Also check for covered processes mentioned in the doc
        for line in process_text.split("\n"):
            if "covered" in line.lower() and "S/4HANA IMPACT" in line.upper():
                # Extract the process from the preceding PROCESS line
                pass  # Already captured in gap summary

        if not mod_gaps:
            # Fallback: check for deprecated table references in the process text
            mod_objects = [o for o in system["abap_objects"] if o["module"] == mod]
            deprecated_count = sum(1 for o in mod_objects if o["uses_deprecated_tables"])
            if deprecated_count == 0:
                mod_gaps.append({
                    "process": f"{mod} — Process Review",
                    "ecc_as_is": "Standard ECC processes",
                    "s4hana_to_be": "Mostly covered by S/4HANA standard",
                    "gap_type": "covered",
                    "estimated_effort": "0 weeks",
                    "recommendation": "No significant gaps identified — module is compatible",
                })

        all_gaps.extend(mod_gaps)

        # Coverage stats
        covered_count = sum(1 for g in mod_gaps if g["gap_type"] == "covered")
        config_count = sum(1 for g in mod_gaps if g["gap_type"] == "configuration")
        custom_count = sum(1 for g in mod_gaps if g["gap_type"] == "custom_development")
        total = len(mod_gaps)
        coverage_parts.append(f"{mod}: {covered_count} covered, {config_count} config, {custom_count} custom dev (of {total})")

    # Ensure at least some gaps
    if not all_gaps:
        all_gaps.append({
            "process": "General Process Review",
            "ecc_as_is": "Standard ECC processes",
            "s4hana_to_be": "Mostly covered by S/4HANA standard",
            "gap_type": "covered",
            "estimated_effort": "0 weeks",
            "recommendation": "Minor configuration adjustments needed",
        })

    total_effort_weeks = sum(
        int(g["estimated_effort"].split()[0])
        for g in all_gaps
        if "week" in g["estimated_effort"] and g["estimated_effort"].split()[0].isdigit()
    )

    return {
        "module": module or "all",
        "gaps": all_gaps,
        "coverage_summary": "; ".join(coverage_parts),
        "estimated_total_effort": f"{total_effort_weeks} weeks",
    }


def _mock_code_remediation(system: dict, module: Optional[str]) -> dict:
    """Generate a deterministic code remediation report from mock ECC data."""
    objects = system["abap_objects"]
    if module:
        objects = [o for o in objects if o["module"] == module]

    issues = []
    for obj in objects:
        for table in obj.get("deprecated_table_refs", []):
            replacement = system.get("_table_replacements", {}).get(table, f"S/4HANA replacement for {table}")
            # Look up from simplification list
            for item in system["simplification_list"]:
                if item["object"] == table:
                    replacement = item["s4hana_replacement"]
                    break
            issues.append({
                "object_name": obj["object_name"],
                "issue_type": "deprecated_table",
                "affected_object": table,
                "s4hana_replacement": replacement,
                "remediation_steps": f"Replace all references to {table} in {obj['object_name']} with the S/4HANA equivalent. "
                                     f"Update SELECT statements, data declarations, and any JOIN conditions.",
                "effort_estimate": "2-3 days",
            })
        for fm in obj.get("deprecated_fm_refs", []):
            replacement = "See S/4HANA simplification list"
            for item in system["simplification_list"]:
                if item["object"] == fm:
                    replacement = item["s4hana_replacement"]
                    break
            issues.append({
                "object_name": obj["object_name"],
                "issue_type": "obsolete_fm",
                "affected_object": fm,
                "s4hana_replacement": replacement,
                "remediation_steps": f"Replace CALL FUNCTION '{fm}' with the S/4HANA API or CDS view equivalent in {obj['object_name']}.",
                "effort_estimate": "1-2 days",
            })

    # Check enhancements
    for enh in system["enhancements"]:
        if module and enh["module"] != module:
            continue
        issues.append({
            "object_name": enh["object_name"],
            "issue_type": "user_exit",
            "affected_object": enh["exit_name"],
            "s4hana_replacement": enh["exit_description"],
            "remediation_steps": f"Migrate user-exit {enh['exit_name']} to the S/4HANA BAdI equivalent in {enh['object_name']}.",
            "effort_estimate": "3-5 days",
        })

    return {
        "objects_analyzed": len(objects),
        "issues_found": issues,
        "remediation_summary": f"Found {len(issues)} issues across {len(objects)} analyzed objects. "
                               f"Main concerns: deprecated table references ({sum(1 for i in issues if i['issue_type']=='deprecated_table')}), "
                               f"obsolete function modules ({sum(1 for i in issues if i['issue_type']=='obsolete_fm')}), "
                               f"user-exits ({sum(1 for i in issues if i['issue_type']=='user_exit')}).",
    }


def _mock_ricef(system: dict, module: Optional[str]) -> dict:
    """Generate a deterministic RICEF classification from mock ECC data."""
    all_items = []
    keep_count = modify_count = retire_count = 0

    # ABAP reports
    for obj in system["abap_objects"]:
        if module and obj["module"] != module:
            continue
        if obj["usage_frequency"] == "UNUSED":
            decision = "retire"
            confidence = 0.9
            reasoning = "Object is unused, safe to retire"
            effort = ""
        elif obj["uses_deprecated_tables"]:
            decision = "modify"
            confidence = 0.85
            reasoning = f"Uses deprecated tables: {', '.join(obj['deprecated_table_refs'])}"
            effort = "2-3 days"
        else:
            decision = "keep"
            confidence = 0.8
            reasoning = "No deprecated references, works as-is in S/4HANA"
            effort = ""

        all_items.append({
            "object_name": obj["object_name"],
            "object_type": "Report",
            "decision": decision,
            "confidence": confidence,
            "reasoning": reasoning,
            "estimated_effort": effort,
        })
        if decision == "keep": keep_count += 1
        elif decision == "modify": modify_count += 1
        else: retire_count += 1

    # Enhancements
    for enh in system["enhancements"]:
        if module and enh["module"] != module:
            continue
        all_items.append({
            "object_name": enh["object_name"],
            "object_type": "Enhancement",
            "decision": "modify",
            "confidence": 0.9,
            "reasoning": f"User-exit {enh['exit_name']} deprecated, needs BAdI migration",
            "estimated_effort": "3-5 days",
        })
        modify_count += 1

    # Interfaces
    for iface in system["interfaces"]:
        if module and not iface["object_name"].startswith(f"Z{module}"):
            continue
        if iface["uses_deprecated_objects"]:
            decision = "modify"
            confidence = 0.75
            reasoning = "Interface uses deprecated objects, needs remediation"
            effort = "1 week"
        else:
            decision = "keep"
            confidence = 0.7
            reasoning = "Interface uses standard objects, compatible with S/4HANA"
            effort = ""
        all_items.append({
            "object_name": iface["object_name"],
            "object_type": "Interface",
            "decision": decision,
            "confidence": confidence,
            "reasoning": reasoning,
            "estimated_effort": effort,
        })
        if decision == "keep": keep_count += 1
        elif decision == "modify": modify_count += 1

    # Forms
    for form in system["forms"]:
        if module and form["module"] != module:
            continue
        if form["form_type"] == "SAPSCRIPT":
            decision = "modify"
            confidence = 0.85
            reasoning = "SAPScript is obsolete in S/4HANA, migrate to Adobe Forms"
            effort = "1 week"
        else:
            decision = "keep"
            confidence = 0.6
            reasoning = "SmartForm may need review but generally compatible"
            effort = ""
        all_items.append({
            "object_name": form["object_name"],
            "object_type": "Form",
            "decision": decision,
            "confidence": confidence,
            "reasoning": reasoning,
            "estimated_effort": effort,
        })
        if decision == "keep": keep_count += 1
        elif decision == "modify": modify_count += 1

    return {
        "total_objects": len(all_items),
        "items": all_items,
        "summary": {"keep": keep_count, "modify": modify_count, "retire": retire_count},
    }


def _mock_data_mapping(system: dict, module: Optional[str]) -> dict:
    """Generate a deterministic data mapping report from mock ECC data."""
    mappings = []
    source_tables = []
    target_tables = []

    for item in system["simplification_list"]:
        if item["object_type"] != "TABLE":
            continue
        table = item["object"]
        replacement_text = item["s4hana_replacement"]
        # Extract target table from replacement text
        target_match = re.search(r"Replaced by (\w+)", replacement_text)
        target_table = target_match.group(1) if target_match else "ACDOCA"

        if target_table not in target_tables:
            target_tables.append(target_table)
        if table not in source_tables:
            source_tables.append(table)

        # Generate field-level mappings
        data_model = system["data_model"].get(table, {})
        fields = data_model.get("fields", []) if data_model else []
        if not fields:
            fields = [
                {"field_name": f"{table}_KEY", "data_element": f"{table}_DE_KEY", "length": 10},
                {"field_name": f"{table}_TEXT", "data_element": f"{table}_DE_TXT", "length": 50},
                {"field_name": f"{table}_AMT", "data_element": f"{table}_DE_AMT", "length": 16},
            ]

        for field in fields[:5]:
            mapping_type = "direct"
            logic = ""
            notes = ""
            if "MEINS" in field["field_name"]:
                mapping_type = "transformation"
                logic = "Field length expansion from 3 to 6 characters. Pad with leading zeros."
                notes = "Validate material units of measure against T006A"
            elif "KUNNR" in field["field_name"] or table in ("KNA1", "LFA1"):
                mapping_type = "transformation"
                logic = "Map customer/vendor number to Business Partner (BP) number via CVI mapping table"
                notes = "Requires CVI (Customer Vendor Integration) run"

            mappings.append({
                "source_table": table,
                "source_field": field["field_name"],
                "target_table": target_table,
                "target_field": field["field_name"],
                "mapping_type": mapping_type,
                "transformation_logic": logic,
                "notes": notes,
            })

    return {
        "source_tables": source_tables,
        "target_tables": list(set(target_tables)),
        "mappings": mappings,
        "coverage": f"{len(mappings)} field mappings generated. "
                    f"{sum(1 for m in mappings if m['mapping_type']=='direct')} direct, "
                    f"{sum(1 for m in mappings if m['mapping_type']=='transformation')} transformation.",
    }


_MOCK_GENERATORS = {
    "fit_gap": _mock_fit_gap,
    "code_remediation": _mock_code_remediation,
    "ricef": _mock_ricef,
    "data_mapping": _mock_data_mapping,
}


# ── Public API ─────────────────────────────────────────────────────────────

def run_phase(phase: str, module: Optional[str] = None, use_mock: bool = True) -> dict[str, Any]:
    """Run a migration analysis phase.

    Args:
        phase: One of fit_gap, code_remediation, ricef, data_mapping.
        module: Optional module filter (FI, MM, SD, etc.).
        use_mock: If True, use deterministic mock analysis (no LLM needed).
                   If False, invoke the deep agent (requires Ollama).

    Returns:
        Dict with phase, status, result, and timing info.
    """
    key = _get_key(phase, module)
    start_time = time.strftime("%Y-%m-%dT%H:%M:%S")

    logger.info(f"Running phase: {phase} (module={module}, mock={use_mock})")

    if use_mock:
        # Deterministic fallback — no LLM needed
        system = generate_mock_ecc_system()
        try:
            result = _MOCK_GENERATORS[phase](system, module)
        except Exception as e:
            logger.error(f"Mock phase {phase} failed: {e}", exc_info=True)
            return {
                "phase": phase,
                "status": "failed",
                "module": module,
                "result": None,
                "error": str(e),
                "started_at": start_time,
                "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }

        end_time = time.strftime("%Y-%m-%dT%H:%M:%S")
        result_data = {
            "phase": phase,
            "status": "completed",
            "module": module,
            "result": result,
            "error": None,
            "started_at": start_time,
            "completed_at": end_time,
        }
        _phase_results[key] = result_data
        logger.info(f"Phase {phase} completed (mock mode): {len(str(result))} chars")
        return result_data

    # Live mode — invoke the deep agent with Pydantic validation + retry
    try:
        agent = get_deep_agent()
        prompt = _build_phase_prompt(phase, module)
        model_cls = _PHASE_MODELS.get(phase)

        # Each retry attempt gets a fresh thread_id so prior context doesn't leak.
        thread_id = f"phase-{phase}-{uuid.uuid4().hex[:8]}"
        config = {"configurable": {"thread_id": thread_id}}

        messages_payload = [HumanMessage(content=prompt)]
        result = None
        last_error = None

        for attempt in range(1, MAX_RETRIES + 1):
            logger.info(f"Invoking deep agent for phase {phase} (attempt {attempt}/{MAX_RETRIES}, thread={thread_id})...")
            response = agent.invoke(
                {"messages": messages_payload},
                config=config,
            )

            # Extract the last AI message
            resp_messages = response.get("messages", [])
            answer = ""
            for msg in reversed(resp_messages):
                if hasattr(msg, "content") and msg.content and getattr(msg, "type", "") == "ai":
                    answer = msg.content
                    break

            if not answer:
                last_error = "Agent returned empty response"
                logger.warning(f"Attempt {attempt}: empty response")
                continue

            # Try to extract JSON from the answer
            parsed = _extract_json(answer)
            if parsed is None:
                last_error = f"Could not parse JSON from agent response. Response starts with: {answer[:200]}..."
                logger.warning(f"Attempt {attempt}: JSON parse failed")
                # Ask the agent to fix it
                messages_payload = [
                    HumanMessage(content=prompt),
                    AIMessage(content=answer),
                    HumanMessage(content=(
                        f"Your previous response was not valid JSON. "
                        f"The error was: {last_error}\n\n"
                        f"Please return ONLY a valid JSON object with the exact fields specified. "
                        f"Do NOT include any markdown, prose, tables, or code fences. "
                        f"Start with {{ and end with }}."
                    )),
                ]
                continue

            # Validate against the Pydantic model
            try:
                validated = model_cls.model_validate(parsed)
                result = validated.model_dump()
                logger.info(f"Attempt {attempt}: validation passed for phase {phase}")
                break
            except ValidationError as ve:
                last_error = str(ve)
                logger.warning(f"Attempt {attempt}: Pydantic validation failed: {last_error[:300]}")
                # Send the validation error back to the agent
                messages_payload = [
                    HumanMessage(content=prompt),
                    AIMessage(content=answer),
                    HumanMessage(content=(
                        f"Your JSON response failed validation. Here are the specific errors:\n\n"
                        f"{last_error}\n\n"
                        f"Please fix these errors and return ONLY the corrected JSON object. "
                        f"Do NOT include any markdown, prose, tables, or code fences. "
                        f"Start with {{ and end with }}."
                    )),
                ]
                continue

        if result is None:
            if last_error:
                raise RuntimeError(f"Agent did not produce valid JSON after {MAX_RETRIES} attempts. Last error: {last_error}")
            raise RuntimeError("Agent returned empty response after retries")

        end_time = time.strftime("%Y-%m-%dT%H:%M:%S")
        result_data = {
            "phase": phase,
            "status": "completed",
            "module": module,
            "result": result,
            "error": None,
            "started_at": start_time,
            "completed_at": end_time,
        }
        _phase_results[key] = result_data
        logger.info(f"Phase {phase} completed (live mode): {len(str(result))} chars")
        return result_data

    except Exception as e:
        logger.error(f"Live phase {phase} failed: {e}", exc_info=True)
        end_time = time.strftime("%Y-%m-%dT%H:%M:%S")
        error_data = {
            "phase": phase,
            "status": "failed",
            "module": module,
            "result": None,
            "error": str(e),
            "started_at": start_time,
            "completed_at": end_time,
        }
        _phase_results[key] = error_data
        return error_data


def get_phase_result(phase: str, module: Optional[str] = None) -> dict[str, Any] | None:
    """Get the stored result of a previously run phase."""
    key = _get_key(phase, module)
    return _phase_results.get(key)


def get_all_results() -> dict[str, Any]:
    """Get all stored phase results."""
    return dict(_phase_results)


def clear_results():
    """Clear all stored phase results."""
    _phase_results.clear()