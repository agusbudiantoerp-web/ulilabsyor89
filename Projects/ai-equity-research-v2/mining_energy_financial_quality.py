"""Evidence-based mining and energy financial diagnostics.

Analyst-entered disclosures are summarized with source provenance. No sector
score, commodity benchmark, reserve valuation or investment recommendation is
fabricated from incomplete inputs.
"""
from __future__ import annotations

from financial_statement_sector import SECTOR_GUIDANCE

SECTOR_METRICS = {
    sector: tuple(SECTOR_GUIDANCE[sector]["metrics"])
    for sector in ("Mining", "Energy")
}


def assess_mining_energy_metrics(entries: list[dict] | None, sector: str) -> dict:
    """Return coverage, provenance and limited same-unit consistency checks."""
    if sector not in SECTOR_METRICS:
        raise ValueError("Only Mining and Energy are supported.")
    metrics = SECTOR_METRICS[sector]
    by_metric: dict[str, dict] = {}
    observations: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("sector") != sector:
            continue
        metric = str(entry.get("metric") or "")
        if metric not in metrics:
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
        row = {
            "metric": metric, "value": value, "unit": unit,
            "source_page": entry.get("source_page"),
            "page_count": entry.get("page_count"),
            "source_line": entry.get("source_line"),
            "document_sha256": entry.get("document_sha256"),
            "evidence_status": "REVIEW REQUIRED" if source_ok else "SOURCE EVIDENCE INCOMPLETE",
        }
        observations.append(row)
        by_metric.setdefault(metric, row)

    rows = [
        by_metric.get(metric, {
            "metric": metric, "value": None, "unit": None,
            "source_page": None, "page_count": None, "source_line": None,
            "document_sha256": None, "evidence_status": "NOT PROVIDED",
        })
        for metric in metrics
    ]
    checks = []

    def same_unit_check(left: str, right: str, label: str, relation: str) -> None:
        a, b = by_metric.get(left), by_metric.get(right)
        if not a or not b or a["value"] is None or b["value"] is None:
            status, detail = "NOT ASSESSED", "Both metrics require source-backed numeric values."
        elif not a["unit"] or a["unit"] != b["unit"]:
            status, detail = "NOT ASSESSED", "Units differ or are missing; no arithmetic is performed."
        elif relation == "le" and a["value"] <= b["value"]:
            status, detail = "LOGICALLY CONSISTENT", f"{left} does not exceed {right}."
        elif relation == "le":
            status, detail = "REVIEW REQUIRED", f"{left} exceeds {right}; verify period, product and definitions."
        elif relation == "positive" and a["value"] > 0 and b["value"] > 0:
            status, detail = "POSITIVE VALUES", "Both disclosed values are positive; this is not a performance rating."
        else:
            status, detail = "REVIEW REQUIRED", "A non-positive value requires source and unit review."
        checks.append({"check": label, "status": status, "detail": detail})

    if sector == "Mining":
        same_unit_check(
            "Sales volume", "Production and sales volume",
            "Sales volume / production disclosure review", "le",
        )
        price = by_metric.get("Realized commodity price")
        cost = by_metric.get("Cash cost per tonne / unit")
        if price and cost:
            if price["value"] is None or cost["value"] is None or not price["unit"] or price["unit"] != cost["unit"]:
                checks.append({
                    "check": "Realized price less cash cost",
                    "status": "NOT ASSESSED",
                    "detail": "Both values and identical units are required. Different product, currency or cost basis must not be netted.",
                })
            else:
                checks.append({
                    "check": "Realized price less cash cost",
                    "status": "INDICATIVE SPREAD — REVIEW REQUIRED",
                    "detail": f"Arithmetic spread: {price['value'] - cost['value']:.6g} {price['unit']}; excludes royalties, logistics, sustaining capital, taxes and other costs.",
                })

    evidence_count = sum(row["evidence_status"] == "REVIEW REQUIRED" for row in rows)
    return {
        "sector": sector, "metric_rows": rows, "all_observations": observations,
        "consistency_checks": checks, "evidence_count": evidence_count,
        "expected_metric_count": len(metrics),
        "coverage_pct": evidence_count / len(metrics) * 100,
        "limitations": [
            "Coverage is the count of source-traceable metric categories, not an operating or financial health score.",
            "Multiple observations are retained in the evidence table; no period aggregation or unit conversion is performed.",
            "Mining cash cost and AISC definitions vary by commodity, product, mine boundary, by-product credits and sustaining-capital treatment.",
            "Production, sales, realized price, stripping, reserves and capex must be aligned by product, period, ownership and reporting basis.",
            "Energy contracts, fuel pass-through, hedging, availability, decommissioning and leverage require asset- and contract-specific review.",
            "No reserve valuation, commodity forecast, regulatory compliance conclusion, peer benchmark or investment recommendation is generated.",
        ],
    }
