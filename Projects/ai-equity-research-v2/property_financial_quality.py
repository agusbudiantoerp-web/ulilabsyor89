"""Evidence-based property and real-estate financial diagnostics.

This module preserves analyst-entered observations and checks basic source,
unit and percentage consistency. It does not value landbanks or projects.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

PROPERTY_METRICS = tuple(SECTOR_GUIDANCE["Property"]["metrics"])
PERCENT_METRICS = {
    "Cash collection vs pre-sales", "Recurring rental occupancy",
    "Project completion / construction progress",
    "Revenue recognized vs cash collected",
}


def assess_property_metrics(entries: list[dict] | None) -> dict:
    """Summarize property-sector evidence without creating a health score."""
    by_metric: dict[str, dict] = {}
    observations: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != "Property":
            continue
        metric = str(entry.get("metric") or "")
        if metric not in PROPERTY_METRICS:
            continue
        try:
            value = float(entry.get("value"))
        except (TypeError, ValueError):
            value = None
        unit = str(entry.get("unit") or "").strip()
        unit_ok = (
            unit.lower() in {"%", "percent", "percentage"}
            if metric in PERCENT_METRICS else bool(unit)
        )
        digest = str(entry.get("document_sha256") or "").lower()
        source_ok = bool(
            len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
            and isinstance(entry.get("source_page"), int)
            and not isinstance(entry.get("source_page"), bool)
            and entry.get("source_page") > 0
            and entry.get("source_line")
            and entry.get("status") == "REVIEW REQUIRED — NOT VERIFIED"
        )
        row = {
            "metric": metric, "value": value, "unit": unit,
            "source_page": entry.get("source_page"),
            "page_count": entry.get("page_count"),
            "source_line": entry.get("source_line"),
            "document_sha256": digest or None,
            "evidence_status": "REVIEW REQUIRED" if source_ok else "SOURCE EVIDENCE INCOMPLETE",
            "unit_status": "UNIT OK" if unit_ok else "CHECK UNIT",
        }
        observations.append(row)
        by_metric.setdefault(metric, row)

    rows = [
        by_metric.get(metric, {
            "metric": metric, "value": None, "unit": None,
            "source_page": None, "page_count": None, "source_line": None,
            "document_sha256": None, "evidence_status": "NOT PROVIDED",
            "unit_status": "NOT AVAILABLE",
        })
        for metric in PROPERTY_METRICS
    ]
    checks = []
    for metric in PERCENT_METRICS:
        item = by_metric.get(metric)
        if item and item["value"] is not None and item["unit"].lower() in {"%", "percent", "percentage"}:
            if not 0 <= item["value"] <= 100:
                checks.append({
                    "check": f"{metric} percentage range",
                    "status": "REVIEW REQUIRED",
                    "detail": "Value is outside 0–100%; verify definition, denominator, period and unit.",
                })

    gearing = by_metric.get("Net gearing")
    if gearing and gearing["value"] is not None and gearing["value"] < 0:
        checks.append({
            "check": "Net gearing sign",
            "status": "REVIEW REQUIRED",
            "detail": "Negative gearing may indicate net cash or a different convention; verify debt, cash and equity definitions.",
        })

    evidence_count = sum(
        row["evidence_status"] == "REVIEW REQUIRED" and row["unit_status"] == "UNIT OK"
        for row in rows
    )
    return {
        "sector": "Property", "metric_rows": rows,
        "all_observations": observations, "consistency_checks": checks,
        "evidence_count": evidence_count,
        "expected_metric_count": len(PROPERTY_METRICS),
        "coverage_pct": evidence_count / len(PROPERTY_METRICS) * 100,
        "limitations": [
            "Coverage counts source-traceable metric categories; it is not a developer or REIT health score.",
            "Pre-sales, recognized revenue and cash collection may differ materially in timing and accounting basis.",
            "Inventory ageing and landbank quality require project-level schedules, title/legal review, valuation and impairment assessment.",
            "Net gearing and interest coverage depend on definitions of debt, cash, EBITDA, interest and equity; no thresholds are imposed.",
            "Occupancy and rental yield require a defined rentable-area or asset denominator and period.",
            "Project completion percentages are not independently validated against engineer-certified progress or cost-to-complete.",
            "No land valuation, project NPV, impairment opinion, peer benchmark or investment recommendation is generated.",
            "Multiple observations are preserved; no period aggregation or unit/currency conversion is performed.",
        ],
    }
