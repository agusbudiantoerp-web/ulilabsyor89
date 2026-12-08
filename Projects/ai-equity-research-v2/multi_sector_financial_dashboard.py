"""Cross-sector summary dashboard for source-backed sector diagnostics."""
from __future__ import annotations

from banking_financial_quality import assess_banking_metrics
from energy_financial_quality import assess_energy_metrics
from insurance_financial_quality import assess_insurance_metrics
from manufacturing_financial_quality import assess_manufacturing_metrics
from mining_energy_financial_quality import assess_mining_energy_metrics
from property_financial_quality import assess_property_metrics


def build_multi_sector_financial_dashboard(entries_by_sector: dict | None) -> dict:
    """Build comparable coverage metadata while preserving sector-specific outputs.

    The dashboard compares evidence coverage only; it deliberately does not
    rank sectors or blend unlike financial metrics into a composite score.
    """
    source = entries_by_sector or {}
    assessors = {
        "Banking": lambda rows: assess_banking_metrics(rows),
        "Insurance": assess_insurance_metrics,
        "Mining": lambda rows: assess_mining_energy_metrics(rows, "Mining"),
        "Energy": assess_energy_metrics,
        "Property": assess_property_metrics,
        "Manufacturing": assess_manufacturing_metrics,
    }
    sector_results = {}
    summary_rows = []
    total_evidence = 0
    total_expected = 0
    for sector, assessor in assessors.items():
        rows = source.get(sector) or []
        result = assessor(rows)
        sector_results[sector] = result
        evidence = int(result.get("evidence_count") or 0)
        expected = int(result.get("expected_metric_count") or 0)
        total_evidence += evidence
        total_expected += expected
        summary_rows.append({
            "sector": sector,
            "evidence-backed metrics": evidence,
            "available metric categories": expected,
            "evidence coverage (%)": round(float(result.get("coverage_pct") or 0), 2),
            "review observations": len(result.get("all_observations") or result.get("metric_rows") or []),
            "interpretation": "EVIDENCE COVERAGE ONLY — NOT A SECTOR RATING",
        })
    return {
        "summary_rows": summary_rows,
        "sector_results": sector_results,
        "total_evidence_count": total_evidence,
        "total_expected_metric_count": total_expected,
        "overall_coverage_pct": (
            total_evidence / total_expected * 100 if total_expected else 0.0
        ),
        "limitations": [
            "This dashboard summarizes source-backed metric coverage, not company quality, sector attractiveness or investment merit.",
            "Sector metrics are not directly comparable; no cross-sector ranking or composite score is calculated.",
            "A sector with no recorded observations is shown with zero coverage, not as a weak or failing business.",
            "All observations remain subject to analyst verification, consistent reporting periods, definitions and units.",
        ],
    }
