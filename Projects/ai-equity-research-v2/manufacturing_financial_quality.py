"""Evidence-based manufacturing and industrial financial diagnostics.

The module checks disclosure completeness and selected working-capital
relationships. It does not infer missing inputs or create a sector score.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

MANUFACTURING_METRICS = tuple(SECTOR_GUIDANCE["Manufacturing"]["metrics"])
PERCENT_METRICS = {"Gross margin by product", "Capacity utilization"}
DAY_METRICS = {
    "Inventory days and obsolescence", "Receivable days / DSO",
    "Payable days / DPO", "Cash conversion cycle (CCC)",
}
MULTIPLE_METRICS = {"Inventory turnover"}


def assess_manufacturing_metrics(entries: list[dict] | None) -> dict:
    """Summarize manufacturing metrics with provenance and cautious checks."""
    by_metric: dict[str, dict] = {}
    observations: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != "Manufacturing":
            continue
        metric = str(entry.get("metric") or "")
        if metric not in MANUFACTURING_METRICS:
            continue
        try:
            value = float(entry.get("value"))
        except (TypeError, ValueError):
            value = None
        unit = str(entry.get("unit") or "").strip()
        normalized_unit = unit.lower()
        if metric in PERCENT_METRICS:
            unit_ok = normalized_unit in {"%", "percent", "percentage"}
        elif metric in DAY_METRICS:
            unit_ok = normalized_unit in {"day", "days", "hari"}
        elif metric in MULTIPLE_METRICS:
            unit_ok = normalized_unit in {"x", "times", "turns", "kali"}
        else:
            unit_ok = bool(unit)
        digest = str(entry.get("document_sha256") or "").lower()
        page = entry.get("source_page")
        source_ok = bool(
            len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
            and isinstance(page, int) and not isinstance(page, bool) and page > 0
            and str(entry.get("source_line") or "").strip()
            and entry.get("status") == "REVIEW REQUIRED — NOT VERIFIED"
        )
        row = {
            "metric": metric, "value": value, "unit": unit,
            "source_page": page, "page_count": entry.get("page_count"),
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
        for metric in MANUFACTURING_METRICS
    ]
    checks = []
    for metric in PERCENT_METRICS:
        item = by_metric.get(metric)
        if item and item["value"] is not None and item["unit"].lower() in {"%", "percent", "percentage"}:
            if not 0 <= item["value"] <= 100:
                checks.append({
                    "check": f"{metric} percentage range",
                    "status": "REVIEW REQUIRED",
                    "detail": "Value is outside 0–100%; verify product mix, denominator, period and unit.",
                })
    for metric in DAY_METRICS:
        item = by_metric.get(metric)
        if item and item["value"] is not None and item["value"] < 0:
            checks.append({
                "check": f"{metric} non-negative value",
                "status": "REVIEW REQUIRED",
                "detail": "Negative days require definition and source review.",
            })
    turnover = by_metric.get("Inventory turnover")
    if turnover and turnover["value"] is not None and turnover["value"] < 0:
        checks.append({
            "check": "Inventory turnover non-negative value",
            "status": "REVIEW REQUIRED",
            "detail": "Negative turnover is unusual; verify COGS and average inventory basis.",
        })

    # CCC is comparable only if all three components are supplied in days.
    dio = by_metric.get("Inventory days and obsolescence")
    dso = by_metric.get("Receivable days / DSO")
    dpo = by_metric.get("Payable days / DPO")
    ccc = by_metric.get("Cash conversion cycle (CCC)")
    if all(item and item["value"] is not None and item["unit"].lower() in {"day", "days", "hari"} for item in (dio, dso, dpo)):
        expected = dio["value"] + dso["value"] - dpo["value"]
        if ccc and ccc["value"] is not None and ccc["unit"].lower() in {"day", "days", "hari"}:
            delta = ccc["value"] - expected
            checks.append({
                "check": "Cash conversion cycle arithmetic",
                "status": "CONSISTENT WITHIN ROUNDING" if abs(delta) <= 1 else "REVIEW REQUIRED",
                "detail": f"Reported CCC {ccc['value']:.6g}; DIO + DSO - DPO equals {expected:.6g}; difference {delta:.6g} days.",
            })
        else:
            checks.append({
                "check": "Cash conversion cycle arithmetic",
                "status": "INDICATIVE COMPONENTS ONLY",
                "detail": f"DIO + DSO - DPO implies {expected:.6g} days; no reported CCC was supplied.",
            })

    evidence_count = sum(
        row["evidence_status"] == "REVIEW REQUIRED" and row["unit_status"] == "UNIT OK"
        for row in rows
    )
    return {
        "sector": "Manufacturing", "metric_rows": rows,
        "all_observations": observations, "consistency_checks": checks,
        "evidence_count": evidence_count,
        "expected_metric_count": len(MANUFACTURING_METRICS),
        "coverage_pct": evidence_count / len(MANUFACTURING_METRICS) * 100,
        "limitations": [
            "Coverage counts source-traceable metric categories; it is not a manufacturing-company health score.",
            "DIO, DSO, DPO and CCC require consistent average balances, cost/revenue denominators and period conventions.",
            "Inventory turnover requires compatible COGS and average inventory; inventory ageing/obsolescence needs SKU-level evidence.",
            "Gross margin by product depends on cost allocation, product mix and accounting policy.",
            "Capacity utilization requires practical/theoretical capacity and downtime definitions.",
            "Maintenance vs expansion capex classification is analyst-entered and is not independently verified.",
            "Working capital requirement is not normalized across business models or seasonal cycles.",
            "No peer benchmark, production efficiency audit, impairment opinion or investment recommendation is generated.",
            "Multiple observations are preserved; no aggregation or unit/currency conversion is performed.",
        ],
    }
