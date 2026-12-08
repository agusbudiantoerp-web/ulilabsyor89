"""Sector-aware interpretation guidance for financial-statement quality screening.

This module does not alter the base score: sector-specific metrics are not yet
extracted consistently enough to justify sector-adjusted numeric thresholds.
"""
from __future__ import annotations

SECTOR_GUIDANCE = {
    "General / non-financial": {
        "focus": ["Cash conversion and working-capital movements", "Accruals and non-cash earnings", "Margin and balance-sheet trend"],
        "metrics": ["Operating cash flow", "Receivables and inventory movements", "Capital expenditure", "Debt maturity and interest cost"],
        "caution": "Use as a broad screening framework; business-model and accounting-policy differences remain material.",
    },
    "Banking": {
        "focus": ["Asset quality and credit-cost cycle", "Funding mix, liquidity and deposit stability", "Capital adequacy and profitability quality"],
        "metrics": ["Gross NPL ratio", "Net NPL ratio", "CKPN coverage ratio", "Cost of credit", "Loan-to-deposit ratio (LDR)", "Net interest margin (NIM)", "Capital adequacy ratio (CAR)", "Common Equity Tier 1 (CET1)", "CASA ratio"],
        "caution": "Corporate cash-conversion, industrial accrual and current-ratio heuristics are generally not suitable as primary bank-quality measures. Review regulatory and bank-specific disclosures.",
    },
    "Insurance": {
        "focus": ["Reserve adequacy and claims development", "Underwriting profitability", "Investment income and solvency"],
        "metrics": ["Incurred loss ratio", "Expense ratio", "Combined ratio", "Gross written premium (GWP) growth", "Net written premium (NWP) growth", "Policy persistency ratio", "Claims reserve / technical provisions", "Claims development / reserve adequacy", "Reinsurance recoverables", "Investment yield", "Risk-based capital (RBC) / solvency ratio"],
        "caution": "Net income and operating cash flow can be distorted by premium collection, claims timing, reserve movements and investment cash flows. Review actuarial disclosures.",
    },
    "Mining": {
        "focus": ["Realized price, volume and product mix", "Cash cost and unit-cost discipline", "Reserve life, stripping and sustaining capital"],
        "metrics": ["Production and sales volume", "Realized commodity price", "Cash cost per tonne / unit", "AISC where relevant", "Stripping ratio and deferred stripping", "Sustaining vs growth capex", "Reserve / resource movement"],
        "caution": "Commodity-price cycles, inventory, overburden/stripping accounting, rehabilitation provisions and sustaining capex can make generic cash-conversion and margin thresholds misleading.",
    },
    "Energy": {
        "focus": ["Contracted vs merchant revenue exposure", "Fuel/feedstock and operating-cost pass-through", "Capital intensity, leverage and decommissioning obligations"],
        "metrics": ["Production / generation volume", "Realized tariff or commodity price", "Availability / utilization", "Capacity factor", "Contracted revenue share", "Unit operating cost", "Fuel / feedstock cost pass-through", "Net debt / EBITDA", "Maintenance capex", "Decommissioning provisions"],
        "caution": "Long-term contracts, hedging, fuel pass-through, asset impairment and decommissioning obligations require business-model-specific review.",
    },
    "Property": {
        "focus": ["Pre-sales and cash collection", "Inventory / landbank quality", "Leverage, refinancing and project delivery"],
        "metrics": ["Pre-sales / marketing sales", "Cash collection vs pre-sales", "Contract liabilities / advances", "Inventory ageing and landbank", "Net gearing", "Interest coverage", "Recurring rental occupancy", "Recurring rental income", "Project completion / construction progress", "Revenue recognized vs cash collected"],
        "caution": "Revenue recognition, project completion, customer advances and landbank valuation make conventional revenue growth and operating cash flow comparisons sensitive to project cycles.",
    },
    "Manufacturing": {
        "focus": ["Gross-margin and product-mix stability", "Inventory and receivables discipline", "Capacity utilization and maintenance investment"],
        "metrics": ["Inventory days and obsolescence", "Inventory turnover", "Receivable days / DSO", "Payable days / DPO", "Cash conversion cycle (CCC)", "Gross margin by product", "Capacity utilization", "Maintenance vs expansion capex", "Maintenance capex", "Expansion capex", "Working capital requirement"],
        "caution": "Working-capital seasonality, inventory write-downs, utilization and capitalized production costs should be reviewed before interpreting accrual or cash-conversion signals.",
    },
}

def build_sector_quality_context(sector: str) -> dict:
    """Return transparent sector review guidance without fabricating a sector score."""
    key = str(sector or "").strip()
    if key not in SECTOR_GUIDANCE:
        raise ValueError("Unsupported sector selection.")
    item = SECTOR_GUIDANCE[key]
    return {
        "sector": key,
        "label": key,
        "focus_areas": list(item["focus"]),
        "recommended_metrics": list(item["metrics"]),
        "caution": item["caution"],
        "scoring_status": "BASE SCORE UNADJUSTED — SECTOR METRICS REQUIRE VERIFIED INPUTS",
        "limitations": [
            "Sector guidance is a qualitative analyst checklist, not a sector benchmark or peer percentile.",
            "No sector-specific numeric threshold is applied to the base earnings-quality score.",
            "Only metrics supported by extracted and analyst-verified source evidence should be added to future sector-specific scoring.",
        ],
    }


def validate_sector_metric_entry(
    sector: str,
    metric: str,
    value: float,
    unit: str,
    source_page: int,
    source_line: str,
    document_sha256: str,
    page_count: int | None = None,
) -> dict:
    """Validate an analyst-entered sector metric and preserve source provenance.

    This function records evidence for review only. It never calculates a
    sector score or treats analyst input as independently verified.
    """
    import math
    context = build_sector_quality_context(sector)
    metric_name = str(metric or "").strip()
    if metric_name not in context["recommended_metrics"]:
        raise ValueError("Metric is not part of the selected sector framework.")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError("Metric value must be a finite number.")
    if not isinstance(source_page, int) or isinstance(source_page, bool) or source_page < 1:
        raise ValueError("Source page must be a positive integer.")
    if page_count is not None:
        if not isinstance(page_count, int) or isinstance(page_count, bool) or page_count < 1:
            raise ValueError("Document page count must be a positive integer.")
        if source_page > page_count:
            raise ValueError("Source page cannot exceed the uploaded document page count.")
    unit_name = str(unit or "").strip()
    if not unit_name:
        raise ValueError("Metric unit is required.")
    source = str(source_line or "").strip()
    if not source:
        raise ValueError("Source line or disclosure reference is required.")
    digest = str(document_sha256 or "").strip().lower()
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("A valid source document SHA-256 is required.")
    return {
        "sector": sector,
        "metric": metric_name,
        "value": float(value),
        "unit": unit_name,
        "source_page": source_page,
        "page_count": page_count,
        "source_line": source,
        "document_sha256": digest,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def append_sector_metric_entry(existing_entries: list[dict], entry: dict) -> list[dict]:
    """Append a sector metric once per document, metric and source page."""
    if not isinstance(entry, dict):
        raise ValueError("Sector metric entry must be a dictionary.")
    identity = (
        str(entry.get("document_sha256") or "").lower(),
        str(entry.get("sector") or ""),
        str(entry.get("metric") or ""),
        entry.get("source_page"),
    )
    if not identity[0] or not identity[1] or not identity[2] or identity[3] is None:
        raise ValueError("Sector metric entry is missing its deduplication identity.")
    for existing in existing_entries or []:
        existing_identity = (
            str(existing.get("document_sha256") or "").lower(),
            str(existing.get("sector") or ""),
            str(existing.get("metric") or ""),
            existing.get("source_page"),
        )
        if existing_identity == identity:
            raise ValueError("This sector metric is already recorded for the same document and source page.")
    return [*(existing_entries or []), dict(entry)]
