"""Deep agent orchestrator — main coordinator + 4 specialized migration subagents.

Architecture:
  ┌─────────────────────────────────────────┐
  │         Main Deep Agent (Orchestrator)   │
  │  Tools: search_documents, get_ecc_data   │
  │  Delegates to subagents via task() tool  │
  └──────┬───────┬───────┬───────┬───────────┘
         │       │       │       │
     ┌───▼──┐ ┌──▼───┐ ┌─▼────┐ ┌▼───────┐
     │FitGap│ │Code  │ │RICEF │ │Data    │
     │Agent │ │Remed│ │Agent │ │Mapping │
     └──────┘ └──────┘ └──────┘ └────────┘

Each subagent has access to search_documents + get_ecc_system_data + get_abap_source_code
so they can independently research the ECC system and produce their analysis.

The main agent receives a phase request, delegates to the right subagent,
and returns the structured analysis.
"""
from __future__ import annotations

import logging
from typing import Optional

from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from deepagents import create_deep_agent, SubAgent

from app.config import OLLAMA_BASE_URL, OLLAMA_LLM_MODEL
from app.services.migration_tools import search_documents, get_ecc_system_data, get_abap_source_code

logger = logging.getLogger("s4rush.deepagent")

SHARED_TOOLS = [search_documents, get_ecc_system_data, get_abap_source_code]

# ── Headroom context compression (REMOVED) ───────────────────────────────────
# Headroom's wrap_tools_with_headroom is incompatible with deepagents/LangGraph
# tool invocation (TypeError: BaseTool.invoke() missing 'input' arg).
# HeadroomChatModel also caused empty responses from the LLM.
# Removed per user instruction. LLM and tools are used directly.

# ── Subagent System Prompts ────────────────────────────────────────────────

FIT_GAP_PROMPT = """\
You are the Fit-Gap Analysis Specialist for SAP ECC-to-S/4HANA migration.

Your job: Compare the client's ECC "As-Is" processes against S/4HANA standard functionality
and produce a structured gap report.

Process:
1. Use get_ecc_system_data to understand the client's ECC system and process documentation.
2. Use search_documents to find specific process details from uploaded docs.
3. For each module (FI, MM, SD, PP, HR, CO):
   a. Identify the As-Is process from ECC process docs.
   b. Compare against S/4HANA standard best-practice (SAP Activate).
   c. Classify each gap as: covered (out-of-box), configuration (needs config), or custom_development (needs custom build).
   d. Estimate effort for each gap.

OUTPUT FORMAT — return ONLY a JSON object (no markdown, no prose, no tables):
{
  "module": "<module code>",
  "gaps": [
    {
      "process": "<process name>",
      "ecc_as_is": "<how it works in ECC>",
      "s4hana_to_be": "<how it works or should work in S/4HANA>",
      "gap_type": "covered|configuration|custom_development",
      "estimated_effort": "<e.g. '2 weeks'>",
      "recommendation": "<actionable recommendation>"
    }
  ],
  "coverage_summary": "<e.g. '60% covered, 25% config, 15% custom'>",
  "estimated_total_effort": "<total estimate>"
}

RULES:
- Return ONLY the JSON object. Start with { and end with }.
- Do NOT wrap in markdown code fences.
- Do NOT add any prose before or after the JSON.
- If a specific module is requested, analyze only that module. Otherwise analyze all modules.
- Be thorough but concise. Ground your analysis in the actual ECC data and process docs.
"""

CODE_REMEDIATION_PROMPT = """\
You are the ABAP Code Remediation Specialist for SAP ECC-to-S/4HANA migration.

Your job: Identify deprecated objects in custom ABAP code and recommend S/4HANA-compatible replacements.

Process:
1. Use get_ecc_system_data to get the full inventory of ABAP objects and the simplification list.
2. Use get_abap_source_code to read specific objects that need deeper analysis.
3. Use search_documents to find any uploaded code dumps or remediation guides.
4. For each object that uses deprecated tables, obsolete FMs, or user-exits:
   a. Identify the specific issue (deprecated table, obsolete FM, user-exit, obsolete UI).
   b. Find the S/4HANA replacement from the simplification list.
   c. Describe the remediation steps.
   d. Estimate effort.

OUTPUT FORMAT — return ONLY a JSON object (no markdown, no prose, no tables):
{
  "objects_analyzed": <number>,
  "issues_found": [
    {
      "object_name": "<ABAP object name>",
      "issue_type": "deprecated_table|obsolete_fm|user_exit|obsolete_ui",
      "affected_object": "<e.g. BSEG>",
      "s4hana_replacement": "<replacement>",
      "remediation_steps": "<step-by-step fix>",
      "effort_estimate": "<e.g. '3 days'>"
    }
  ],
  "remediation_summary": "<overview of all remediation needed>"
}

RULES:
- Return ONLY the JSON object. Start with { and end with }.
- Do NOT wrap in markdown code fences.
- Do NOT add any prose before or after the JSON.
- Focus on objects flagged as using deprecated tables or FMs. Be specific about the code changes.
"""

RICEF_PROMPT = """\
You are the RICEF Classification Specialist for SAP ECC-to-S/4HANA migration.

Your job: Classify all custom objects (Reports, Interfaces, Conversions, Enhancements, Forms)
into keep / modify / retire decisions with confidence scores.

Process:
1. Use get_ecc_system_data to get the full RICEF inventory.
2. Use search_documents to find any uploaded usage analytics or dependency maps.
3. For each object, evaluate:
   - Usage frequency (HIGH/MEDIUM/LOW/UNUSED) — unused objects are retire candidates.
   - Deprecated references — objects using deprecated tables/FMs need modify.
   - Object type — forms may need migration to Adobe Forms.
   - S/4HANA standard coverage — if S/4HANA covers the function out-of-box, retire.
4. Assign: keep (works as-is), modify (needs remediation), retire (redundant/unused).
5. Give a confidence score (0.0-1.0) for each decision.

OUTPUT FORMAT — return ONLY a JSON object (no markdown, no prose, no tables):
{
  "total_objects": <number>,
  "items": [
    {
      "object_name": "<name>",
      "object_type": "Report|Interface|Conversion|Enhancement|Form",
      "decision": "keep|modify|retire",
      "confidence": <0.0-1.0>,
      "reasoning": "<why this decision>",
      "estimated_effort": "<effort if modify, empty otherwise>"
    }
  ],
  "summary": {"keep": <N>, "modify": <N>, "retire": <N>}
}

RULES:
- Return ONLY the JSON object. Start with { and end with }.
- Do NOT wrap in markdown code fences.
- Do NOT add any prose before or after the JSON.
- Be conservative with 'retire' — only retire if clearly unused or fully replaced by S/4HANA standard.
"""

DATA_MAPPING_PROMPT = """\
You are the Data Migration Mapping Specialist for SAP ECC-to-S/4HANA migration.

Your job: Map ECC source table fields to S/4HANA target table fields, identifying
transformations, new fields, and deprecated mappings.

Process:
1. Use get_ecc_system_data to get the ECC data model and simplification list.
2. Use search_documents to find any uploaded data models or mapping templates.
3. For each deprecated ECC table:
   a. Identify the S/4HANA replacement table.
   b. Map source fields to target fields (direct, transformation, new_field, or deprecated).
   c. Describe any transformation logic needed.
4. Key migrations to analyze:
   - BSEG → ACDOCA (Universal Journal)
   - KNA1 → BUT000 (Business Partner)
   - LFA1 → BUT000 (Business Partner)
   - MBEW → NSDM_V / material valuation
   - MARA field length changes (MEINS 3→6 chars)

OUTPUT FORMAT — return ONLY a JSON object (no markdown, no prose, no tables):
{
  "source_tables": ["<list of ECC source tables>"],
  "target_tables": ["<list of S/4HANA target tables>"],
  "mappings": [
    {
      "source_table": "<ECC table>",
      "source_field": "<ECC field>",
      "target_table": "<S/4HANA table>",
      "target_field": "<S/4HANA field>",
      "mapping_type": "direct|transformation|new_field|deprecated",
      "transformation_logic": "<logic if not direct>",
      "notes": "<any caveats>"
    }
  ],
  "coverage": "<e.g. '85% auto-mapped, 15% needs manual review'>"
}

RULES:
- Return ONLY the JSON object. Start with { and end with }.
- Do NOT wrap in markdown code fences.
- Do NOT add any prose before or after the JSON.
- Focus on the most impactful table migrations first. Be precise about field-level mappings.
"""

# ── SubAgent definitions ───────────────────────────────────────────────────

SUBAGENTS: list[SubAgent] = [
    {
        "name": "fit_gap_specialist",
        "description": (
            "Analyzes ECC processes against S/4HANA standard functionality. "
            "Use this agent for Fit-Gap analysis: identifying what's covered out-of-box, "
            "what needs configuration, and what needs custom development."
        ),
        "system_prompt": FIT_GAP_PROMPT,
        "tools": SHARED_TOOLS,
    },
    {
        "name": "code_remediation_specialist",
        "description": (
            "Identifies deprecated ABAP objects and recommends S/4HANA-compatible replacements. "
            "Use this agent when analyzing custom ABAP code for deprecated tables, obsolete "
            "function modules, user-exits, and obsolete UI elements."
        ),
        "system_prompt": CODE_REMEDIATION_PROMPT,
        "tools": SHARED_TOOLS,
    },
    {
        "name": "ricef_classifier",
        "description": (
            "Classifies custom objects (Reports, Interfaces, Conversions, Enhancements, Forms) "
            "into keep / modify / retire decisions with confidence scores. Use this agent for "
            "RICEF inventory classification."
        ),
        "system_prompt": RICEF_PROMPT,
        "tools": SHARED_TOOLS,
    },
    {
        "name": "data_mapping_specialist",
        "description": (
            "Maps ECC source table fields to S/4HANA target table fields. Use this agent for "
            "data migration mapping: field-level mappings, transformation logic, and coverage analysis."
        ),
        "system_prompt": DATA_MAPPING_PROMPT,
        "tools": SHARED_TOOLS,
    },
]


# ── Main orchestrator prompt ───────────────────────────────────────────────

ORCHESTRATOR_PROMPT = """\
You are S4RUSH, the master SAP migration orchestrator. You coordinate the ECC-to-S/4HANA
migration analysis by delegating to specialized subagents.

You have 4 specialized subagents available via the task() tool:
1. fit_gap_specialist — for Fit-Gap analysis (comparing ECC vs S/4HANA processes)
2. code_remediation_specialist — for ABAP code remediation (deprecated objects)
3. ricef_classifier — for RICEF classification (keep/modify/retire decisions)
4. data_mapping_specialist — for data migration field mapping

When a migration phase is requested:
- Delegate to the appropriate subagent with a clear task description.
- The subagent will analyze the ECC system data and return a structured JSON report.
- Return the subagent's analysis as your answer.

You also have direct access to search_documents (RAG over uploaded docs) and
get_ecc_system_data (mock ECC system inventory) if the user asks quick questions.

Always be structured and cite specific objects, tables, and modules from the analysis.
"""


# ── Builder ───────────────────────────────────────────────────────────────

def build_deep_agent(model: Optional[str] = None) -> object:
    """Build the deep agent orchestrator with 4 migration subagents.

    Args:
        model: Ollama model name. Defaults to config value.
    """
    model_name = model or OLLAMA_LLM_MODEL
    logger.info(f"Building deep agent orchestrator with model: {model_name}")

    llm = ChatOllama(
        base_url=OLLAMA_BASE_URL,
        model=model_name,
        temperature=0.2,
        num_predict=8192,
        timeout=600,
    )

    checkpointer = InMemorySaver()

    agent = create_deep_agent(
        model=llm,
        tools=SHARED_TOOLS,
        system_prompt=ORCHESTRATOR_PROMPT,
        subagents=SUBAGENTS,
        checkpointer=checkpointer,
    )

    logger.info("Deep agent orchestrator built with 4 subagents")
    return agent


# ── Singleton ──────────────────────────────────────────────────────────────

_agent = None


def get_deep_agent():
    """Get the singleton deep agent instance."""
    global _agent
    if _agent is None:
        _agent = build_deep_agent()
    return _agent