"""Evidence-based energy and utilities financial diagnostics.

This module organizes source-backed operating and financial disclosures. It
does not forecast commodity prices, value assets, or assess regulatory tariffs.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

ENERGY_METRICS = tuple(SECTOR_GUIDANCE["Energy"]["metrics"])
PERCENT_METRICS = {
    "Availability / utilization", "Capacity factor",
    "Contracted revenue share", "Fuel / feedstock cost pass-through",
}
MULTIPLE_METRICS = {"Net debt / EBITDA"}


def assess_energy_metrics(entries: list[dict] | None) -> dict:
    """Summarize energy metrics, evidence coverage and simple range checks."""
    by_metric: dict[str, dict] = {}
    observations: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != "Energy":
            continue
        metric = str(entry.get("metric") or "")
        if metric not in ENERGY_METRICS:
            continue
        try:
            value = float(entry.get("value"))
        except (TypeError, ValueError):
            value = None
        unit = str(entry.get("unit") or "").strip()
        unit_lower = unit.lower()
        if metric in PERCENT_METRICS:
            unit_ok = unit_lower in {"%", "percent", "percentage"}
        elif metric in MULTIPLE_METRICS:
            unit_ok = unit_lower in {"x", "times", "multiple"}
        else:
            unit_ok = bool(unit)
        digest = str(entry.get("document_sha256") or "").lower()
        page = entry.get("source_page")
        page_count = entry.get("page_count")
        source_ok = bool(
            len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
            and isinstance(page, int) and not isinstance(page, bool) and page > 0
            and (page_count is None or (
                isinstance(page_count, int) and not isinstance(page_count, bool)
                and page_count > 0 and page <= page_count
            ))
            and str(entry.get("source_line") or "").strip()
            and entry.get("status") == "REVIEW REQUIRED — NOT VERIFIED"
        )
        row = {
            "metric": metric, "value": value, "unit": unit,
            "source_page": page, "page_count": page_count,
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
        for metric in ENERGY_METRICS
    ]
    checks = []
    for metric in PERCENT_METRICS:
        item = by_metric.get(metric)
        if item and item["value"] is not None and item["unit"].lower() in {"%", "percent", "percentage"}:
            if not 0 <= item["value"] <= 100:
                checks.append({
                    "check": f"{metric} percentage range",
                    "status": "REVIEW REQUIRED",
                    "detail": "Value is outside 0–100%; verify denominator, measurement period and definition.",
                })
    leverage = by_metric.get("Net debt / EBITDA")
    if leverage and leverage["value"] is not None and leverage["value"] < 0:
        checks.append({
            "check": "Net debt / EBITDA sign",
            "status": "REVIEW REQUIRED",
            "detail": "Negative ratio may reflect net cash or negative EBITDA; verify calculation and do not interpret as low leverage automatically.",
        })
    availability = by_metric.get("Availability / utilization")
    capacity = by_metric.get("Capacity factor")
    if availability and capacity and availability["value"] is not None and capacity["value"] is not None:
        if availability["unit"].lower() in {"%", "percent", "percentage"} and capacity["unit"].lower() in {"%", "percent", "percentage"}:
            if capacity["value"] > availability["value"]:
                checks.append({
                    "check": "Capacity factor vs availability",
                    "status": "REVIEW REQUIRED",
                    "detail": "Capacity factor exceeds availability; verify gross/net generation, outage and denominator conventions.",
                })

    evidence_count = sum(
        row["evidence_status"] == "REVIEW REQUIRED" and row["unit_status"] == "UNIT OK"
        for row in rows
    )
    return {
        "sector": "Energy", "metric_rows": rows,
        "all_observations": observations, "consistency_checks": checks,
        "evidence_count": evidence_count,
        "expected_metric_count": len(ENERGY_METRICS),
        "coverage_pct": evidence_count / len(ENERGY_METRICS) * 100,
        "limitations": [
            "Coverage counts source-traceable metric categories; it is not an energy-company health score.",
            "Availability, utilization and capacity factor use different denominators and must not be treated as interchangeable.",
            "Contracted revenue share requires a defined contract horizon, volume/price basis and treatment of take-or-pay clauses.",
            "Fuel/feedstock pass-through depends on contract formula, timing lag, caps, hedging and regulatory mechanisms.",
            "Net debt / EBITDA is sensitive to lease liabilities, restricted cash, project finance and EBITDA adjustments.",
            "Decommissioning provisions require asset-level engineering estimates, discount rates, inflation and legal obligations.",
            "No tariff forecast, commodity forecast, regulatory compliance opinion, asset valuation, peer benchmark or investment recommendation is generated.",
            "Multiple source observations are preserved; no period aggregation or unit/currency conversion is performed.",
        ],
    }
