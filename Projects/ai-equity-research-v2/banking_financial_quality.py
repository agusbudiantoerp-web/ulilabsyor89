"""Evidence-based diagnostics for analyst-entered bank financial metrics.

This module checks evidence coverage and a small set of logical relationships.
It deliberately does not apply regulatory thresholds, peer benchmarks, or
credit ratings because jurisdiction, bank type, reporting basis, and period
must be established before such comparisons are meaningful.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

BANK_METRICS = tuple(SECTOR_GUIDANCE["Banking"]["metrics"])
PERCENT_METRICS = set(BANK_METRICS)


def assess_banking_metrics(entries: list[dict] | None) -> dict:
    """Summarize source-backed bank metrics and transparent logical checks."""
    rows_by_metric: dict[str, dict] = {}
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != "Banking":
            continue
        metric = str(entry.get("metric") or "")
        if metric not in BANK_METRICS or metric in rows_by_metric:
            continue
        try:
            numeric_value = float(entry.get("value"))
        except (TypeError, ValueError):
            numeric_value = None
        unit = str(entry.get("unit") or "").strip()
        source_ok = bool(
            entry.get("document_sha256")
            and entry.get("source_page")
            and entry.get("source_line")
            and entry.get("status") == "REVIEW REQUIRED — NOT VERIFIED"
        )
        unit_ok = unit.lower() in {"%", "percent", "percentage"}
        rows_by_metric[metric] = {
            "metric": metric, "value": numeric_value, "unit": unit,
            "source_page": entry.get("source_page"),
            "page_count": entry.get("page_count"),
            "source_line": entry.get("source_line"),
            "document_sha256": entry.get("document_sha256"),
            "evidence_status": "REVIEW REQUIRED" if source_ok else "SOURCE EVIDENCE INCOMPLETE",
            "unit_status": "UNIT OK" if unit_ok else "CHECK UNIT",
        }

    metric_rows = [
        rows_by_metric.get(metric, {
            "metric": metric, "value": None, "unit": None,
            "source_page": None, "page_count": None, "source_line": None,
            "document_sha256": None, "evidence_status": "NOT PROVIDED",
            "unit_status": "NOT AVAILABLE",
        })
        for metric in BANK_METRICS
    ]
    checks = []

    def check_le(left: str, right: str, label: str) -> None:
        a, b = rows_by_metric.get(left), rows_by_metric.get(right)
        if not a or not b or a["value"] is None or b["value"] is None:
            status, detail = "NOT ASSESSED", "Both source-backed metrics are required."
        elif a["unit"] != b["unit"]:
            status, detail = "NOT ASSESSED", "Units differ; values are not compared."
        elif a["value"] <= b["value"]:
            status, detail = "LOGICALLY CONSISTENT", f"{left} does not exceed {right}."
        else:
            status, detail = "REVIEW REQUIRED", f"{left} exceeds {right}; verify definitions, period and source."
        checks.append({"check": label, "status": status, "detail": detail})

    check_le("Net NPL ratio", "Gross NPL ratio", "Net NPL should generally not exceed gross NPL")
    check_le("Common Equity Tier 1 (CET1)", "Capital adequacy ratio (CAR)", "CET1 should not exceed total CAR on the same basis")

    for metric, row in rows_by_metric.items():
        if row["value"] is None or row["unit"].lower() not in {"%", "percent", "percentage"}:
            continue
        if row["value"] < 0 or (metric in {"Gross NPL ratio", "Net NPL ratio", "CASA ratio", "Capital adequacy ratio (CAR)", "Common Equity Tier 1 (CET1)"} and row["value"] > 100):
            checks.append({
                "check": f"{metric} percentage range",
                "status": "REVIEW REQUIRED",
                "detail": "Value is outside a basic mathematical percentage range; verify unit and source. No regulatory threshold is implied.",
            })

    evidence_count = sum(
        1 for row in metric_rows
        if row["evidence_status"] == "REVIEW REQUIRED" and row["unit_status"] == "UNIT OK"
    )
    return {
        "sector": "Banking", "metric_rows": metric_rows,
        "consistency_checks": checks, "evidence_count": evidence_count,
        "expected_metric_count": len(BANK_METRICS),
        "coverage_pct": evidence_count / len(BANK_METRICS) * 100,
        "limitations": [
            "Coverage measures supplied metrics with source references and expected units; it is not a bank health score.",
            "Comparisons require identical reporting periods, consolidation basis, definitions and currency/unit conventions.",
            "NPL, CKPN, cost of credit, LDR, NIM, CAR, CET1 and CASA definitions may differ by jurisdiction and institution.",
            "No OJK/BI regulatory compliance conclusion, peer benchmark, credit rating or investment recommendation is generated.",
            "When multiple source observations exist for one metric, this view does not aggregate them; inspect the full source-entry table.",
        ],
    }
