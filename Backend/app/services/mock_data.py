"""Mock data generator — simulates an ECC system export for testing and validation.

Produces realistic-looking:
- Custom ABAP objects (reports, enhancements, interfaces, forms)
- ECC process documentation
- Data model / table inventory
- Simplification list items
- RICEF inventory

All data is deterministic (seeded) so tests are reproducible.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

random.seed(42)

# ── Tables that change in S/4HANA ──────────────────────────────────────────

DEPRECATED_TABLES = {
    "BSEG": "Replaced by ACDOCA (Universal Journal). All finance line items consolidated.",
    "BSID": "Replaced by ACDOCA. Customer open items merged into Universal Journal.",
    "BSIK": "Replaced by ACDOCA. Vendor open items merged into Universal Journal.",
    "BSAS": "Replaced by ACDOCA. G/L account items merged into Universal Journal.",
    "MBEW": "Replaced by NSDM_V (material valuation). Data model simplified.",
    "MSEG": "Still exists but structure changed. Many fields deprecated.",
    "VBAK": "Still exists but sales document header fields restructured.",
    "VBAP": "Sales document item fields restructured. Some fields moved to CDS views.",
    "KNC1": "Replaced by ACDOCA. Customer G/L balances now in Universal Journal.",
    "LFC1": "Replaced by ACDOCA. Vendor G/L balances now in Universal Journal.",
    "SKA1": "G/L account master restructured. New field structure in S/4HANA.",
    "SKB1": "Company code G/L fields consolidated into SKA1.",
    "MARA": "Material master. MEINS field length changed from 3 to 6 characters.",
    "KNA1": "Customer master replaced by BP (Business Partner) model (BUT000).",
    "LFA1": "Vendor master replaced by BP (Business Partner) model (BUT000).",
}

DEPRECATED_FM = {
    "SD_SALES_DOCUMENT_READ": "Obsolete. Use CDS view I_SalesDocument or API SD_SALES_ORDER_READ_SRV.",
    "BAPI_MATERIAL_SAVEDATA": "Still functional but deprecated. Use BAPI_MATERIAL_SAVEDATA_V2 or OData API.",
    "REUSE_ALV_GRID_DISPLAY": "Obsolete. Use CL_SALV_TABLE or Fiori elements.",
    "BAPI_ACC_DOCUMENT_POST": "Still works but field mapping changed. Use BAPI_ACC_DOCUMENT_POST_V2.",
    "CONVERT_TO_LOCAL_CURRENCY": "Deprecated. Use FM CURRENCY_CONVERSION or CDS-based conversion.",
    "SO_NEW_DOCUMENT_ATT_SEND_API1": "Obsolete. Use CL_BCS for email sending.",
}

USER_EXITS = {
    "EXIT_SAPLMGMU_001": "Material master user-exit. Deprecated. Migrate to BAdI BADI_MATERIAL_MASTER.",
    "EXIT_SAPLV01Z_001": "Material classification user-exit. Deprecated. Use BAdI BADI_CLASSIFICATION.",
    "EXIT_SAPLFCPD_001": "Customer master user-exit. Deprecated. Use CVI_BAPI_CUSTOMER_*.",
    "EXIT_SAPLSV03_001": "Address user-exit. Deprecated. Use BAdI BUPA_ADDR_*.",
}

ABAP_OBJECT_NAMES = [
    "ZFI_AR_AGING", "ZFI_GL_RECON", "ZFI_AP_AGING", "ZFI_TAX_REPORT",
    "ZMM_STOCK_VAL", "ZMM_PURCHASE_RPT", "ZMM_MATERIAL_MASTER_SYNC",
    "ZSD_ORDER_TRACK", "ZSD_DELIVERY_RPT", "ZSD_INVOICE_AUDIT",
    "ZPP_PROD_ORDER_RPT", "ZPP_CAPACITY_PLN", "ZPP_MRP_LIST",
    "ZHR_PAYROLL_SUMMARY", "ZHR_HEADCOUNT_RPT",
    "ZCO_COST_CENTER_RPT", "ZCO_PROFITABILITY",
    "ZMM_STOCK_VALUATION", "ZFI_BSEG_RECON", "ZSD_CREDIT_CHECK",
    "ZMM_BATCH_TRACE", "ZFI_ACDOCA_SIMULATOR", "ZSD_PRICING_AUDIT",
    "ZPP_BACKFLUSH_RPT", "ZHR_TIME_SHEET", "ZCO_OPA_REPORT",
]

ENHANCEMENT_NAMES = [
    "MZMM0001", "MFI0002", "MSD0003", "MPP0004", "MHR0005",
    "MCO0006", "ZENHANCEMENT_001", "ZENHANCEMENT_002",
]

INTERFACE_NAMES = [
    "ZIDOC_ORDERS05_IN", "ZIDOC_ORDERS05_OUT", "ZRFC_MATERIAL_MASTER",
    "ZRFC_CUSTOMER_SYNC", "ZRFC_VENDOR_SYNC", "ZFILE_BANK_BAI2",
    "ZFILE_PRICAT_INBOUND", "ZRFC_SD_ORDER_CREATE",
    "ZIDOC_INVOIC02_IN", "ZIDOC_DELVRY03_OUT",
]

FORM_NAMES = [
    "ZFORM_INVOICE", "ZFORM_DELIVERY_NOTE", "ZFORM_PURCHASE_ORDER",
    "ZFORM_SALES_QUOTE", "ZFORM_CHECK_PAYMENT", "ZFORM_DUNNING_LETTER",
]


def _random_abap_code(obj_name: str, uses_deprecated: bool = True) -> str:
    """Generate plausible-looking ABAP source code for an object."""
    table = random.choice(list(DEPRECATED_TABLES.keys())) if uses_deprecated else "MARA"
    fm = random.choice(list(DEPRECATED_FM.keys())) if uses_deprecated else "BAPI_MATERIAL_GETLIST"

    code = f"""REPORT  {obj_name.lower()}.

TYPES: BEGIN OF ty_data,
         bukrs TYPE bkpf-bukrs,
         belnr TYPE bkpf-belnr,
         gjahr TYPE bkpf-gjahr,
         amount TYPE bseg-dmbtr,
       END OF ty_data.

DATA: it_data TYPE TABLE OF ty_data,
      wa_data TYPE ty_data.

START-OF-SELECTION.
  SELECT bukrs belnr gjahr
    FROM bkpf
    INTO CORRESPONDING FIELDS OF TABLE it_data
    WHERE bukrs = '1000'
      AND gjahr = '2024'.

  LOOP AT it_data INTO wa_data.
    SELECT SINGLE dmbtr
      FROM {table}
      INTO wa_data-amount
      WHERE belnr = wa_data-belnr
        AND gjahr = wa_data-gjahr.
    MODIFY it_data FROM wa_data.
  ENDLOOP.

  CALL FUNCTION '{fm}'
    EXPORTING
      iv_material = 'TESTMAT'
    TABLES
      return      = DATA(lt_return).

  CALL FUNCTION 'REUSE_ALV_GRID_DISPLAY'
    EXPORTING
      i_structure_name = 'TY_DATA'
    TABLES
      t_outtab         = it_data.
"""
    return code


def _random_process_doc(module: str) -> str:
    """Generate a process documentation snippet for an ECC module.

    Each doc includes: As-Is process description, custom objects used,
    deprecated references, and explicit S/4HANA impact notes so the LLM
    can identify fit-gaps when running in live mode.
    """
    docs = {
        "FI": """Finance (FI) — Process Documentation (As-Is)

MODULE: Finance (FI)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-11-15

PROCESS 1: Accounts Receivable Aging (Daily)
- Custom report ZFI_AR_AGING runs at 6 AM via background job SM36.
- Reads BSEG (accounting document segment) and BSID (customer open items).
- Groups by customer (KNA1-KUNNR), aging bucket (0-30, 31-60, 61-90, 90+).
- Outputs ALV grid via REUSE_ALV_GRID_DISPLAY to SAP Spool.
- S/4HANA IMPACT: BSEG and BSID are replaced by ACDOCA (Universal Journal).
  All finance line items are consolidated into ACDOCA. The report must be
  rewritten to query ACDOCA instead. REUSE_ALV_GRID_DISPLAY is obsolete;
  migrate to CL_SALV_TABLE or Fiori elements.

PROCESS 2: G/L Reconciliation (Weekly)
- Custom report ZFI_GL_RECON reconciles G/L balances.
- Compares KNC1 (customer G/L balances) vs BSEG totals.
- Flags mismatches for manual review via workflow.
- S/4HANA IMPACT: KNC1 is replaced by ACDOCA. Reconciliation logic must
  be updated to use ACDOCA line items instead of index tables.

PROCESS 3: Tax Reporting (Monthly)
- ZFI_TAX_REPORT generates tax filing data.
- Reads BSET (tax document) for all postings.
- Exports to CSV for tax team via custom file interface.
- S/4HANA IMPACT: BSET is replaced by ACDOCA with tax fields. The tax
  reporting data model is simplified in S/4HANA — tax data is available
  directly in ACDOCA fields (TAXIT, TAXCD, TXJCD).

PROCESS 4: Document Posting Enhancement
- Enhancement MFI0002: User-exit on document posting validates
  cost center against CO hierarchy. Uses EXIT_SAPLFCPD_001.
- S/4HANA IMPACT: EXIT_SAPLFCPD_001 is deprecated. Must migrate to
  BAdI BADI_FIN_DOCUMENT_POST or the S/4HANA validation framework.

PROCESS 5: New GL Document Splitting
- Currently using classic GL (not New GL).
- Document splitting is not active.
- S/4HANA IMPACT: S/4HANA requires New GL with document splitting.
  This is a mandatory configuration step — not optional. All document
  types must be configured for splitting. This is a configuration gap.

PROCESS 6: Asset Accounting
- Custom report ZFI_ASSET_DEPRECIATION reads ANLA (asset master) and ANLB
  (asset depreciation terms). Calculates depreciation via AFAB.
- S/4HANA IMPACT: Asset accounting tables restructured in S/4HANA.
  ANLA/ANLB still exist but the depreciation engine changed. The new
  Asset Accounting (New) is mandatory. Requires migration via transaction
  FAA_DE_EASY_TRANSF.

GAP SUMMARY FOR FI:
- BSEG -> ACDOCA: 3 reports need rewrite (ZFI_AR_AGING, ZFI_GL_RECON, ZFI_TAX_REPORT)
- KNC1 -> ACDOCA: 1 report needs rewrite (ZFI_GL_RECON)
- REUSE_ALV_GRID_DISPLAY -> CL_SALV_TABLE: 3 reports need UI migration
- EXIT_SAPLFCPD_001 -> BAdI: 1 enhancement migration
- New GL document splitting: mandatory configuration
- Asset Accounting New: mandatory migration""",

        "MM": """Materials Management (MM) — Process Documentation (As-Is)

MODULE: Materials Management (MM)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-10-22

PROCESS 1: Inventory Valuation (Daily)
- Custom report ZMM_STOCK_VAL reports inventory valuation.
- Reads MBEW for material standard/moving average prices.
- Joins with MSEG for stock quantities. Calculates total inventory value by plant.
- S/4HANA IMPACT: MBEW is replaced by NSDM_V (material valuation).
  The material valuation data model is simplified in S/4HANA. Report must
  be rewritten to query NSDM_V or the new CDS view I_MaterialValuation.

PROCESS 2: Purchase Order Reporting (Daily)
- ZMM_PURCHASE_RPT lists open purchase orders.
- Reads EKKO/EKPO for open POs.
- Uses BAPI_MATERIAL_SAVEDATA for material master updates.
- S/4HANA IMPACT: BAPI_MATERIAL_SAVEDATA is deprecated. Use
  BAPI_MATERIAL_SAVEDATA_V2 or the OData API API_MATERIAL_SRV.
  EKKO/EKPO still exist but some fields are restructured.

PROCESS 3: Material Master Enhancement
- Enhancement MZMM0001: User-exit EXIT_SAPLMGMU_001
  validates material type on create/change.
- S/4HANA IMPACT: EXIT_SAPLMGMU_001 is deprecated. Migrate to
  BAdI BADI_MATERIAL_MASTER.

PROCESS 4: Material Master Synchronization
- ZMM_MATERIAL_MASTER_SYNC: RFC interface syncs material masters between
  ECC and legacy WMS system via ZRFC_MATERIAL_MASTER.
- S/4HANA IMPACT: MARA material master table still exists but MEINS
  field length changed from 3 to 6 characters. Interface must handle
  field length expansion. Validate all UoM values against T006A.

PROCESS 5: Material Classification
- Custom classification interface uses material class type 001.
- Reads AUSP table for characteristic values.
- S/4HANA IMPACT: Classification tables unchanged but performance improved
  with HANA. No code change needed — this is covered out-of-box.

GAP SUMMARY FOR MM:
- MBEW -> NSDM_V: 1 report needs rewrite (ZMM_STOCK_VAL)
- BAPI_MATERIAL_SAVEDATA -> BAPI_MATERIAL_SAVEDATA_V2: 1 interface update
- EXIT_SAPLMGMU_001 -> BADI_MATERIAL_MASTER: 1 enhancement migration
- MARA MEINS field length 3->6: 1 interface needs validation update
- Material classification: covered (no change needed)""",

        "SD": """Sales & Distribution (SD) — Process Documentation (As-Is)

MODULE: Sales & Distribution (SD)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-12-01

PROCESS 1: Sales Order Tracking
- ZSD_ORDER_TRACK: Tracks sales order lifecycle.
- Calls function module SD_SALES_DOCUMENT_READ for order details.
- Reads VBAK/VBAP for header/item data.
- Displays via REUSE_ALV_GRID_DISPLAY.
- S/4HANA IMPACT: SD_SALES_DOCUMENT_READ is obsolete. Replace with
  CDS view I_SalesDocument or API SD_SALES_ORDER_READ_SRV (OData).
  VBAK/VBAP restructured — some fields moved to CDS views.

PROCESS 2: Delivery Management
- ZSD_DELIVERY_RPT: Open delivery report.
- Reads LIKP/LIPS for delivery items. Flags overdue deliveries.
- S/4HANA IMPACT: LIKP/LIPS still exist but with restructured fields.
  Use CDS views I_OutboundDelivery and I_OutboundDeliveryItem.

PROCESS 3: Billing Audit
- ZSD_INVOICE_AUDIT: Billing audit.
- Reads VBRK/VBRP for invoice data.
- Cross-checks with BSEG for posted revenue.
- S/4HANA IMPACT: BSEG replaced by ACDOCA. Invoice-to-revenue
  reconciliation must use ACDOCA instead of BSEG.

PROCESS 4: Credit Management
- ZSD_CREDIT_CHECK: Credit limit validation.
- Reads KNKK (credit master) and KNKA (credit limit).
- S/4HANA IMPACT: Credit management tables restructured. KNKK/KNKA
  replaced by UKM_EXPOSURE and UKM_COMMITMENT. Credit management
  is now integrated with FSCM (Financial Supply Chain Management).

PROCESS 5: Customer Master Data
- Customer master maintained via XD01/XD02.
- Customer data in KNA1 (general), KNB1 (company code), KNVV (sales area).
- S/4HANA IMPACT: Customer master replaced by Business Partner (BP).
  KNA1 -> BUT000 (Business Partner General). Requires CVI (Customer
  Vendor Integration) migration. This is a mandatory configuration step.

GAP SUMMARY FOR SD:
- SD_SALES_DOCUMENT_READ -> CDS view I_SalesDocument: 1 report rewrite
- BSEG -> ACDOCA: 1 report update (ZSD_INVOICE_AUDIT)
- KNKK/KNKA -> UKM_EXPOSURE: 1 report rewrite (ZSD_CREDIT_CHECK)
- KNA1 -> BUT000 (Business Partner): configuration + migration
- REUSE_ALV_GRID_DISPLAY -> CL_SALV_TABLE: 1 report UI migration""",

        "PP": """Production Planning (PP) — Process Documentation (As-Is)

MODULE: Production Planning (PP)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-09-18

PROCESS 1: Production Order Reporting
- ZPP_PROD_ORDER_RPT: Production order status report.
- Reads AFKO (order header) and AFPO (order item).
- Calculates variance vs standard cost from KEKO.
- S/4HANA IMPACT: AFKO/AFPO still exist. KEKO restructured.
  Variance calculation logic changed — use new CDS views for
  cost variance analysis. Report needs minor update for KEKO changes.

PROCESS 2: Capacity Planning
- ZPP_CAPACITY_PLN: Capacity planning report.
- Reads CRHD (work center) and AFVOD (operation dates).
- Identifies overloaded work centers.
- S/4HANA IMPACT: CRHD still exists. AFVOD renamed to AFVC.
  Report must update table reference from AFVOD to AFVC.
  Also available: CDS view I_WorkCenterCapacity.

PROCESS 3: Backflush Verification
- ZPP_BACKFLUSH_RPT: Backflush verification.
- Reads MSEG for goods movements against production orders.
- Validates material consumption vs BOM components.
- S/4HANA IMPACT: MSEG still exists but structure changed.
  New material document model with MLCD table for material ledger.
  Report needs update for new MSEG field structure.

PROCESS 4: MRP List Generation
- ZPP_MRP_LIST: Custom MRP list report.
- Reads MDTB (MRP table) for material requirements.
- S/4HANA IMPACT: MDTB is obsolete in S/4HANA with MRP Live.
  Use MDPS or the new MRP Live CDS views. Report must be
  completely rewritten for the new MRP Live architecture.

GAP SUMMARY FOR PP:
- KEKO restructured: 1 report needs minor update
- AFVOD -> AFVC: 1 report table reference update
- MSEG structure changed: 1 report needs update
- MDTB -> MDPS/MRP Live: 1 report needs complete rewrite""",

        "HR": """Human Resources (HR) — Process Documentation (As-Is)

MODULE: Human Resources (HR)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-08-30

PROCESS 1: Payroll Summary
- ZHR_PAYROLL_SUMMARY: Monthly payroll summary.
- Reads PA0008 (basic pay infotype).
- Calculates gross/net by employee group.
- S/4HANA IMPACT: HR tables unchanged in S/4HANA. Payroll infotypes
  still exist. This report is covered — no change needed.

PROCESS 2: Headcount Reporting
- ZHR_HEADCOUNT_RPT: Headcount by department.
- Reads PA0001 (org assignment infotype).
- Joins with T503 (employee subgroup).
- S/4HANA IMPACT: PA0001 still exists. T503 still exists.
  Covered out-of-box. No code change needed.

PROCESS 3: Time Sheet Integration
- Custom interface ZHR_TIME_SHEET reads CATSDB (time sheet table).
- Sends time data to third-party payroll system via file interface.
- S/4HANA IMPACT: CATSDB still exists in S/4HANA. Interface is
  compatible. Covered — no change needed.

GAP SUMMARY FOR HR:
- All HR processes are covered out-of-box in S/4HANA.
- No deprecated table references detected.
- No user-exits requiring migration.
- HR module has the lowest migration effort.""",

        "CO": """Controlling (CO) — Process Documentation (As-Is)

MODULE: Controlling (CO)
SYSTEM: ECC 6.0 EHP8
LAST UPDATED: 2023-11-08

PROCESS 1: Cost Center Reporting
- ZCO_COST_CENTER_RPT: Cost center actuals vs budget.
- Reads CSKS (cost center master) and COEP (CO postings).
- Compares with budget from KPZ2.
- S/4HANA IMPACT: COEP is replaced by ACDOCA for actuals. Budget
  data moved to FMBDT or ACDOCP (planning). Report must be rewritten
  to read ACDOCA for actuals instead of COEP.

PROCESS 2: Profitability Analysis
- ZCO_PROFITABILITY: Profitability analysis report.
- Reads CE1xxxx (profitability segment) for revenue postings.
- Uses PA0001 for revenue postings.
- S/4HANA IMPACT: CO-PA tables restructured. CE1xxxx replaced by
  ACDOCA with profitability characteristics. Report must use
  ACDOCA-based CDS views for CO-PA data.

PROCESS 3: Internal Order Settlement
- Custom program ZCO_ORDER_SETTLE settles internal orders.
- Reads COBRA (order master) and COEP for settlement.
- S/4HANA IMPACT: COBRA still exists. COEP replaced by ACDOCA.
  Settlement logic must read ACDOCA instead of COEP for actuals.

PROCESS 4: Profit Center Hierarchy
- Custom report ZCO_PROFIT_CENTER reads CEPC (profit center master).
- Displays profit center hierarchy.
- S/4HANA IMPACT: CEPC still exists. Profit center hierarchy is
  maintained via transaction KE53. Covered — no code change needed.

GAP SUMMARY FOR CO:
- COEP -> ACDOCA: 2 reports need rewrite (ZCO_COST_CENTER_RPT, ZCO_ORDER_SETTLE)
- CE1xxxx -> ACDOCA CO-PA: 1 report needs rewrite (ZCO_PROFITABILITY)
- CEPC: covered (no change needed)
- Profit center hierarchy: covered (configuration only)""",
    }
    return docs.get(module, "Process documentation not available for this module.")


def generate_mock_ecc_system() -> dict[str, Any]:
    """Generate a complete mock ECC system inventory.

    Returns a dict with:
    - abap_objects: list of custom ABAP reports with code + metadata
    - enhancements: user-exits and BAdIs
    - interfaces: IDoc/RFC/file interfaces
    - forms: SAPScript/SmartForms
    - process_docs: per-module process documentation
    - simplification_list: deprecated tables/FMs/exits
    - data_model: key ECC tables with field info
    """
    # ABAP Reports
    abap_objects = []
    for name in ABAP_OBJECT_NAMES:
        uses_deprecated = random.random() > 0.25
        table_refs = random.sample(list(DEPRECATED_TABLES.keys()), k=random.randint(1, 3))
        fm_refs = random.sample(list(DEPRECATED_FM.keys()), k=random.randint(0, 2)) if uses_deprecated else []

        obj = {
            "object_name": name,
            "object_type": random.choice(["REPORT", "PROGRAM", "FUNCTION_GROUP"]),
            "module": name[1:3] if len(name) > 3 else "XX",
            "description": f"Custom {name[1:3]} report for ECC system",
            "uses_deprecated_tables": uses_deprecated,
            "deprecated_table_refs": table_refs if uses_deprecated else [],
            "deprecated_fm_refs": fm_refs if uses_deprecated else [],
            "usage_frequency": random.choice(["HIGH", "MEDIUM", "LOW", "UNUSED"]),
            "lines_of_code": random.randint(50, 800),
            "last_modified": f"20{random.randint(18, 23)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "source_code": _random_abap_code(name, uses_deprecated),
        }
        abap_objects.append(obj)

    # Enhancements
    enhancements = []
    for name in ENHANCEMENT_NAMES:
        exit_name = random.choice(list(USER_EXITS.keys()))
        enhancements.append({
            "object_name": name,
            "object_type": "USER_EXIT",
            "exit_name": exit_name,
            "exit_description": USER_EXITS[exit_name],
            "module": name[1:3] if len(name) > 3 else "XX",
            "usage_frequency": random.choice(["HIGH", "MEDIUM", "LOW"]),
            "deprecated": True,
        })

    # Interfaces
    interfaces = []
    for name in INTERFACE_NAMES:
        interfaces.append({
            "object_name": name,
            "object_type": "IDOC" if "IDOC" in name else "RFC" if "RFC" in name else "FILE",
            "direction": "INBOUND" if "IN" in name or "INBOUND" in name else "OUTBOUND",
            "frequency": random.choice(["DAILY", "WEEKLY", "HOURLY", "ON_DEMAND"]),
            "uses_deprecated_objects": random.random() > 0.4,
            "description": f"Interface {name} for data exchange",
        })

    # Forms
    forms = []
    for name in FORM_NAMES:
        forms.append({
            "object_name": name,
            "object_type": random.choice(["SAPSCRIPT", "SMARTFORM", "PDF_FORM"]),
            "form_type": random.choice(["SAPSCRIPT", "SMARTFORM", "PDF_FORM"]),
            "module": name[5:7] if len(name) > 7 else "XX",
            "usage_frequency": random.choice(["HIGH", "MEDIUM", "LOW"]),
            "description": f"Output form {name}",
        })

    # Process docs
    modules = ["FI", "MM", "SD", "PP", "HR", "CO"]
    process_docs = {m: _random_process_doc(m) for m in modules}

    # Simplification list
    simplification_list = []
    for table, replacement in DEPRECATED_TABLES.items():
        simplification_list.append({
            "object": table,
            "object_type": "TABLE",
            "status": "DEPRECATED" if "Replaced" in replacement else "MODIFIED",
            "s4hana_replacement": replacement,
        })
    for fm, replacement in DEPRECATED_FM.items():
        simplification_list.append({
            "object": fm,
            "object_type": "FUNCTION_MODULE",
            "status": "OBSOLETE" if "Obsolete" in replacement else "DEPRECATED",
            "s4hana_replacement": replacement,
        })
    for exit_name, replacement in USER_EXITS.items():
        simplification_list.append({
            "object": exit_name,
            "object_type": "USER_EXIT",
            "status": "DEPRECATED",
            "s4hana_replacement": replacement,
        })

    # Data model
    data_model = {}
    for table in list(DEPRECATED_TABLES.keys())[:8]:
        data_model[table] = {
            "fields": [
                {"field_name": f"{table}_FIELD_{i}", "data_element": f"{table}_DE_{i}", "length": random.choice([4, 8, 10, 16, 50])}
                for i in range(1, random.randint(3, 7))
            ],
            "description": f"ECC table {table} — {DEPRECATED_TABLES.get(table, 'Standard ECC table')}",
            "s4hana_status": "DEPRECATED" if table in DEPRECATED_TABLES else "UNCHANGED",
        }

    return {
        "system_id": "EC1",
        "client": "100",
        "description": "Mock ECC 6.0 system for migration testing",
        "abap_objects": abap_objects,
        "enhancements": enhancements,
        "interfaces": interfaces,
        "forms": forms,
        "process_docs": process_docs,
        "simplification_list": simplification_list,
        "data_model": data_model,
        "stats": {
            "total_abap_objects": len(abap_objects),
            "total_enhancements": len(enhancements),
            "total_interfaces": len(interfaces),
            "total_forms": len(forms),
            "total_deprecated_items": len(simplification_list),
        },
    }


def save_mock_data(output_dir: Path) -> dict[str, str]:
    """Generate mock data and save as individual JSON files in output_dir.

    Returns a dict mapping file_id -> file_path.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    system = generate_mock_ecc_system()

    files = {}

    # Save each section as a separate file for vectorization
    sections = {
        "abap_objects": system["abap_objects"],
        "enhancements": system["enhancements"],
        "interfaces": system["interfaces"],
        "forms": system["forms"],
        "simplification_list": system["simplification_list"],
        "data_model": system["data_model"],
    }

    for section_name, data in sections.items():
        path = output_dir / f"ecc_{section_name}.json"
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        files[section_name] = str(path)

    # Process docs as text files
    for module, doc_text in system["process_docs"].items():
        path = output_dir / f"ecc_process_{module.lower()}.txt"
        path.write_text(doc_text, encoding="utf-8")
        files[f"process_{module}"] = str(path)

    # Full system inventory summary
    summary_path = output_dir / "ecc_system_inventory.json"
    summary = {k: v for k, v in system.items() if k != "source_code"}
    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    files["system_inventory"] = str(summary_path)

    return files