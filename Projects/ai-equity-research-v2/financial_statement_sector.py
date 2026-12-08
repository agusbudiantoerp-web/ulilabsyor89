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
        "metrics": ["NPL gross/net and coverage (CKPN)", "Cost of credit", "Loan-to-deposit ratio", "Net interest margin", "CAR / CET1", "CASA ratio"],
        "caution": "Corporate cash-conversion, industrial accrual and current-ratio heuristics are generally not suitable as primary bank-quality measures. Review regulatory and bank-specific disclosures.",
    },
    "Insurance": {
        "focus": ["Reserve adequacy and claims development", "Underwriting profitability", "Investment income and solvency"],
        "metrics": ["Loss / claims ratio", "Expense ratio and combined ratio", "Premium growth and persistency", "Technical reserves", "Risk-based capital / solvency ratio"],
        "caution": "Net income and operating cash flow can be distorted by premium collection, claims timing, reserve movements and investment cash flows. Review actuarial disclosures.",
    },
    "Mining": {
        "focus": ["Realized price, volume and product mix", "Cash cost and unit-cost discipline", "Reserve life, stripping and sustaining capital"],
        "metrics": ["Production and sales volume", "Realized commodity price", "Cash cost per tonne / unit", "AISC where relevant", "Stripping ratio and deferred stripping", "Sustaining vs growth capex", "Reserve / resource movement"],
        "caution": "Commodity-price cycles, inventory, overburden/stripping accounting, rehabilitation provisions and sustaining capex can make generic cash-conversion and margin thresholds misleading.",
    },
    "Energy": {
        "focus": ["Contracted vs merchant revenue exposure", "Fuel/feedstock and operating-cost pass-through", "Capital intensity, leverage and decommissioning obligations"],
        "metrics": ["Production / generation volume", "Realized tariff or commodity price", "Availability / utilization", "Unit operating cost", "Net debt / EBITDA", "Maintenance capex", "Decommissioning provisions"],
        "caution": "Long-term contracts, hedging, fuel pass-through, asset impairment and decommissioning obligations require business-model-specific review.",
    },
    "Property": {
        "focus": ["Pre-sales and cash collection", "Inventory / landbank quality", "Leverage, refinancing and project delivery"],
        "metrics": ["Pre-sales / marketing sales", "Cash collection vs pre-sales", "Contract liabilities / advances", "Inventory ageing and landbank", "Net gearing", "Interest coverage", "Recurring rental occupancy"],
        "caution": "Revenue recognition, project completion, customer advances and landbank valuation make conventional revenue growth and operating cash flow comparisons sensitive to project cycles.",
    },
    "Manufacturing": {
        "focus": ["Gross-margin and product-mix stability", "Inventory and receivables discipline", "Capacity utilization and maintenance investment"],
        "metrics": ["Inventory days and obsolescence", "Receivable days / DSO", "Payable days / DPO", "Gross margin by product", "Capacity utilization", "Maintenance vs expansion capex"],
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
