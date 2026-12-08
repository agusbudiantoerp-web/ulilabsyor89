"""Evidence-based insurance financial quality diagnostics.

This module checks source coverage and selected arithmetic relationships only.
It does not perform actuarial reserve valuation, regulatory RBC assessment,
or insurance-company credit/investment scoring.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

INSURANCE_METRICS = tuple(SECTOR_GUIDANCE["Insurance"]["metrics"])
PERCENT_METRICS = {
    "Incurred loss ratio", "Expense ratio", "Combined ratio",
    "Gross written premium (GWP) growth", "Net written premium (NWP) growth",
    "Policy persistency ratio", "Investment yield",
    "Risk-based capital (RBC) / solvency ratio",
}


def assess_insurance_metrics(entries: list[dict] | None) -> dict:
    """Summarize analyst-entered insurance metrics with document provenance."""
    by_metric: dict[str, dict] = {}
    observations: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != "Insurance":
            continue
        metric = str(entry.get("metric") or "")
        if metric not in INSURANCE_METRICS:
            continue
        try:
            value = float(entry.get("value"))
        except (TypeError, ValueError):
            value = None
        unit = str(entry.get("unit") or "").strip()
        source_ok = bool(
            entry.get("document_sha256") and entry.get("source_page")
            and entry.get("source_line")
            and entry.get("status") == "REVIEW REQUIRED — NOT VERIFIED"
        )
        unit_ok = (
            unit.lower() in {"%", "percent", "percentage"}
            if metric in PERCENT_METRICS else bool(unit)
        )
        row = {
            "metric": metric, "value": value, "unit": unit,
            "source_page": entry.get("source_page"),
            "page_count": entry.get("page_count"),
            "source_line": entry.get("source_line"),
            "document_sha256": entry.get("document_sha256"),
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
        for metric in INSURANCE_METRICS
    ]
    checks = []
    loss = by_metric.get("Incurred loss ratio")
    expense = by_metric.get("Expense ratio")
    combined = by_metric.get("Combined ratio")
    if not loss or not expense or not combined or any(
        item["value"] is None for item in (loss, expense, combined)
    ):
        checks.append({
            "check": "Combined ratio arithmetic",
            "status": "NOT ASSESSED",
            "detail": "Incurred loss ratio, expense ratio and combined ratio are all required.",
        })
    elif len({loss["unit"], expense["unit"], combined["unit"]}) != 1:
        checks.append({
            "check": "Combined ratio arithmetic",
            "status": "NOT ASSESSED",
            "detail": "Units differ; values are not compared.",
        })
    else:
        expected = loss["value"] + expense["value"]
        difference = combined["value"] - expected
        checks.append({
            "check": "Combined ratio arithmetic",
            "status": "CONSISTENT WITHIN ROUNDING" if abs(difference) <= 0.5 else "REVIEW REQUIRED",
            "detail": (
                f"Reported combined ratio {combined['value']:.6g}; loss plus expense "
                f"equals {expected:.6g}; difference {difference:.6g} {combined['unit']}."
            ),
        })

    persistency = by_metric.get("Policy persistency ratio")
    if persistency and persistency["value"] is not None and persistency["unit"].lower() in {"%", "percent", "percentage"}:
        if not 0 <= persistency["value"] <= 100:
            checks.append({
                "check": "Policy persistency percentage range",
                "status": "REVIEW REQUIRED",
                "detail": "Value is outside 0–100%; verify denominator, cohort, period and unit.",
            })

    for metric in ("Incurred loss ratio", "Expense ratio", "Combined ratio", "Risk-based capital (RBC) / solvency ratio"):
        item = by_metric.get(metric)
        if item and item["value"] is not None and item["value"] < 0:
            checks.append({
                "check": f"{metric} non-negative value",
                "status": "REVIEW REQUIRED",
                "detail": "Negative value requires source, definition and unit review.",
            })

    evidence_count = sum(
        row["evidence_status"] == "REVIEW REQUIRED" and row["unit_status"] == "UNIT OK"
        for row in rows
    )
    return {
        "sector": "Insurance", "metric_rows": rows,
        "all_observations": observations, "consistency_checks": checks,
        "evidence_count": evidence_count,
        "expected_metric_count": len(INSURANCE_METRICS),
        "coverage_pct": evidence_count / len(INSURANCE_METRICS) * 100,
        "limitations": [
            "Coverage counts source-traceable metric categories; it is not an insurer health score.",
            "Combined-ratio arithmetic is a basic check only; numerator, denominator, reinsurance basis and reporting periods must match.",
            "Claims reserve adequacy requires actuarial methods, development triangles, assumptions and specialist review; this module does not estimate it.",
            "Persistency requires a defined cohort, measurement window and policy-count or premium basis.",
            "Investment yield depends on asset mix, valuation basis, realized/unrealized gains and average invested assets.",
            "RBC / solvency definitions and regulatory thresholds vary by jurisdiction and entity; no compliance conclusion is generated.",
            "No peer benchmark, actuarial opinion, credit rating or investment recommendation is generated.",
            "Multiple source observations are preserved; no period aggregation or currency/unit conversion is performed.",
        ],
    }
