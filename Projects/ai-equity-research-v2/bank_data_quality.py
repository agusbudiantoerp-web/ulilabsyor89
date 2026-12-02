"""Bank fundamental validation and provenance controls.

Official statement inputs may enter RIM only through the reviewed statement
bridge. A populated provider field or legacy boolean never grants VERIFIED.
"""
from __future__ import annotations

import math
import re
from datetime import date
from urllib.parse import urlsplit


BANK_RATIO_FIELDS = ("NPL gross (%)", "CAR (%)", "LDR (%)", "NIM (%)")

# Domains whose filings can qualify as official source references. New issuers
# should be added only after their ownership is checked.
ISSUER_SOURCE_DOMAINS = {
    "BBCA": ("bca.co.id",),
    "BBRI": ("bri.co.id", "ir-bri.com"),
    "BMRI": ("bankmandiri.co.id",),
}
REGULATOR_SOURCE_DOMAINS = ("ojk.go.id", "idx.co.id")
US_REGULATOR_SOURCE_DOMAINS = ("sec.gov",)


def _num(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None



def _validate_core_fundamentals_attestation(data: dict, attestation: dict | None) -> tuple[bool, list[str]]:
    """Validate that the exact RIM inputs are tied to a reviewed issuer filing.

    Values in the attestation must already be normalized to absolute IDR, not
    millions/billions. A legacy boolean flag is deliberately not accepted.
    """
    reasons = []
    if not isinstance(attestation, dict):
        return False, ["Structured core-fundamentals attestation is missing."]
    ticker = str(data.get("ticker") or "").upper().replace(".JK", "").strip()
    att_ticker = str(attestation.get("ticker") or "").upper().replace(".JK", "").strip()
    if not ticker or att_ticker != ticker:
        reasons.append("Attestation ticker does not match the valuation ticker.")
    period = str(attestation.get("period") or "").strip()
    try:
        date.fromisoformat(period)
    except (TypeError, ValueError):
        reasons.append("Attestation period must be a valid ISO date.")
    if period and (
        str(data.get("latest_balance_period") or "")[:10] != period
        or str(data.get("latest_financial_period") or "")[:10] != period
    ):
        reasons.append("Attestation period must match both RIM statement periods.")
    if str(attestation.get("currency") or "").upper() != "IDR":
        reasons.append("Core statement values must be normalized to IDR.")
    if str(attestation.get("unit") or "").upper() != "IDR":
        reasons.append("Core statement values must use normalized absolute IDR units.")
    if not str(attestation.get("source_name") or "").strip():
        reasons.append("Core filing source name is missing.")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(attestation.get("document_sha256") or "").strip()):
        reasons.append("Core filing document SHA-256 must be a 64-character hexadecimal digest.")
    parsed = urlsplit(str(attestation.get("source_url") or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = ISSUER_SOURCE_DOMAINS.get(ticker, ()) + REGULATOR_SOURCE_DOMAINS
    if parsed.scheme.lower() != "https" or not any(
        host == domain or host.endswith("." + domain) for domain in allowed
    ) or parsed.username or parsed.password:
        reasons.append("Core filing URL is not an approved HTTPS issuer/regulator URL.")
    if attestation.get("analyst_confirmed") is not True:
        reasons.append("Core filing has not been confirmed by an analyst.")
    pages = attestation.get("pages") if isinstance(attestation.get("pages"), dict) else {}
    required_pages = ("equity", "net_income", "shares", "average_equity")
    if any(not isinstance(pages.get(key), int) or pages.get(key) < 1 for key in required_pages):
        reasons.append("Each core value requires a positive source page reference.")
    values = attestation.get("values") if isinstance(attestation.get("values"), dict) else {}
    ratios = data.get("ratios") or {}
    fields = {
        "equity": ("Total stockholders equity", "equity_basis"),
        "net_income": ("Net income attributable to parent", "earnings_basis"),
        "shares": ("Shares outstanding", "shares_basis"),
        "average_equity": ("Average stockholders equity", "average_equity_basis"),
    }
    for key, (data_key, basis_key) in fields.items():
        att_value = _num(values.get(key))
        used_value = _num(ratios.get(data_key))
        must_be_positive = key in {"equity", "shares", "average_equity"}
        if (att_value is None or used_value is None
                or (must_be_positive and (att_value <= 0 or used_value <= 0))):
            reasons.append(f"Missing or invalid {key} value in filing or RIM inputs.")
            continue
        scale = max(abs(att_value), abs(used_value), 1.0)
        if abs(att_value - used_value) / scale > 0.005:
            reasons.append(f"{key} value does not reconcile to the value used by RIM (tolerance 0.5%).")
        if not str(attestation.get(basis_key) or "").strip():
            reasons.append(f"Explicit accounting basis for {key} is missing.")
    calculated_roe = _num(ratios.get("Calculated ROE (%)"))
    att_values = attestation.get("values") if isinstance(attestation.get("values"), dict) else {}
    att_net_income = _num(att_values.get("net_income"))
    att_average_equity = _num(att_values.get("average_equity"))
    if calculated_roe is None:
        used_net_income = _num(ratios.get("Net income attributable to parent"))
        used_average_equity = _num(ratios.get("Average stockholders equity"))
        if used_net_income is not None and used_average_equity is not None and used_average_equity > 0:
            calculated_roe = used_net_income / used_average_equity * 100.0
    if calculated_roe is None or att_net_income is None or att_average_equity is None or att_average_equity <= 0:
        reasons.append("Calculated ROE is missing or cannot be reconciled to attested earnings and average equity.")
    elif abs(calculated_roe - (att_net_income / att_average_equity * 100.0)) > 0.05:
        reasons.append("Calculated ROE does not reconcile to attested net income and average equity.")
    return not reasons, reasons

def assess_bank_data(data: dict, manual_metrics: dict | None = None,
                     source_name: str | None = None,
                     source_period: str | None = None,
                     source_url: str | None = None,
                     source_confirmed: bool = False,
                     source_document_metadata: dict | None = None,
                     core_fundamentals_attestation: dict | None = None) -> dict:
    ratios = data.get("ratios") or {}
    equity = _num(ratios.get("Total stockholders equity"))
    net_income = _num(ratios.get("Net income attributable to parent"))
    shares = _num(ratios.get("Shares outstanding"))
    price = _num(data.get("price"))
    average_equity = _num(ratios.get("Average stockholders equity"))
    reported_roe = _num(ratios.get("ROE (%)"))

    checks = []
    missing = []
    calculated_roe = None
    if equity is None or equity <= 0:
        missing.append("Total stockholders equity")
    if net_income is None:
        missing.append("Net income attributable to parent")
    if shares is None or shares <= 0:
        missing.append("Shares outstanding")
    if price is None or price <= 0:
        missing.append("Latest market price")

    if equity is not None and equity > 0 and net_income is not None:
        if average_equity is not None and average_equity > 0:
            calculated_roe = net_income / average_equity * 100
            roe_basis = "Net income attributable to parent / average equity"
        else:
            calculated_roe = net_income / equity * 100
            roe_basis = "Net income attributable to parent / closing equity proxy"
        checks.append({
            "Check": "ROE cross-check",
            "Value": calculated_roe,
            "Status": "REVIEW REQUIRED" if average_equity is None else "CALCULATED",
            "Detail": roe_basis,
        })
        if reported_roe is not None:
            difference = abs(calculated_roe - reported_roe)
            checks.append({
                "Check": "Provider ROE vs calculated ROE",
                "Value": difference,
                "Status": "PASS" if difference <= 2.0 else "REVIEW REQUIRED",
                "Detail": "Difference in percentage points; investigate period and equity basis.",
            })

    if equity is not None and shares is not None and shares > 0:
        bvps = equity / shares
        checks.append({
            "Check": "Book value per share",
            "Value": bvps,
            "Status": "CALCULATED",
            "Detail": "Provider-reported total equity divided by shares; verify parent-attributable equity and diluted shares.",
        })

    if price is not None and shares is not None and shares > 0:
        market_cap_proxy = price * shares
        provider_market_cap = _num(ratios.get("Market capitalization"))
        if provider_market_cap and provider_market_cap > 0:
            delta_pct = abs(market_cap_proxy / provider_market_cap - 1) * 100
            checks.append({
                "Check": "Price × shares vs market capitalization",
                "Value": delta_pct,
                "Status": "PASS" if delta_pct <= 5 else "REVIEW REQUIRED",
                "Detail": "Relative difference in percent; corporate actions and share classes may explain variance.",
            })

    entered = {}
    for field in BANK_RATIO_FIELDS:
        raw = (manual_metrics or {}).get(field)
        value = _num(raw)
        entered[field] = None
        if value is not None:
            upper = 1000 if field == "LDR (%)" else 100
            if 0 <= value <= upper:
                entered[field] = value
            else:
                checks.append({
                    "Check": field, "Value": value,
                    "Status": "INVALID",
                    "Detail": f"Expected a value between 0 and {upper}.",
                })

    official_roe = _num((manual_metrics or {}).get("Official reported ROE (%)"))
    entered["Official reported ROE (%)"] = None
    if official_roe is not None:
        if 0 <= official_roe <= 200:
            entered["Official reported ROE (%)"] = official_roe
        else:
            checks.append({
                "Check": "Official reported ROE (%)",
                "Value": official_roe,
                "Status": "INVALID",
                "Detail": "Expected a value between 0 and 200 percent.",
            })

    if entered["Official reported ROE (%)"] is not None and calculated_roe is not None:
        roe_difference = abs(entered["Official reported ROE (%)"] - calculated_roe)
        checks.append({
            "Check": "Official filing ROE vs calculated ROE",
            "Value": roe_difference,
            "Status": "PASS" if roe_difference <= 2.0 else "REVIEW REQUIRED",
            "Detail": (
                "Difference in percentage points. Confirm annualisation, "
                "profit attribution and average-equity definition."
            ),
        })

    source_url_value = str(source_url or "").strip()
    parsed_url = urlsplit(source_url_value)
    source_url_ok = bool(
        parsed_url.scheme.lower() == "https"
        and parsed_url.hostname
        and not parsed_url.username
        and not parsed_url.password
    )

    source_host = (parsed_url.hostname or "").lower().rstrip(".")
    issuer_ticker = str(data.get("ticker") or "").upper().replace(".JK", "").strip()
    issuer_domains = ISSUER_SOURCE_DOMAINS.get(issuer_ticker, ())
    is_idx_ticker = str(data.get("ticker") or "").upper().endswith(".JK")
    applicable_domains = (
        tuple(issuer_domains) + REGULATOR_SOURCE_DOMAINS
        if is_idx_ticker
        else tuple(issuer_domains) + REGULATOR_SOURCE_DOMAINS + US_REGULATOR_SOURCE_DOMAINS
    )
    source_url_official = bool(
        source_url_ok
        and any(
            source_host == domain or source_host.endswith("." + domain)
            for domain in applicable_domains
        )
    )

    core_fundamentals_verified, core_attestation_reasons = _validate_core_fundamentals_attestation(
        data, core_fundamentals_attestation or data.get("core_fundamentals_attestation")
    )

    # The filing period must be a real ISO date and must match the periods
    # from which the app obtained the bank's balance sheet and income statement.
    # Make the provenance of the RIM balance-sheet / earnings inputs explicit.
    # These values are still provider-sourced unless an official statement bridge
    # supplies a separately reviewed dataset; a filing for operating ratios alone
    # does not retroactively make the RIM inputs official.
    core_input_provenance = {
        "provider": str(data.get("data_source") or "Provider not identified"),
        "balance_sheet_period": str(data.get("latest_balance_period") or "Not supplied")[:10],
        "income_statement_period": str(data.get("latest_financial_period") or "Not supplied")[:10],
        "equity_basis": (
            str((core_fundamentals_attestation or data.get("core_fundamentals_attestation") or {}).get("equity_basis"))
            if core_fundamentals_verified else
            "Total stockholders equity (provider field; parent-attributable basis requires filing reconciliation)"
        ),
        "earnings_basis": (
            str((core_fundamentals_attestation or data.get("core_fundamentals_attestation") or {}).get("earnings_basis"))
            if core_fundamentals_verified else
            "Net income attributable to parent (provider field; reporting-period / YTD basis requires reconciliation)"
        ),
        "shares_basis": (
            str((core_fundamentals_attestation or data.get("core_fundamentals_attestation") or {}).get("shares_basis"))
            if core_fundamentals_verified else
            "Shares outstanding (provider field; diluted / treasury-share basis requires reconciliation)"
        ),
    }
    checks.append({
        "Check": "RIM core input provenance",
        "Value": core_input_provenance["provider"],
        "Status": "PASS" if core_fundamentals_verified else "REVIEW REQUIRED",
        "Detail": (
            "Book equity, net income and shares used by RIM are provider fields. "
            "An official ratios PDF does not verify these core valuation inputs; "
            "reconcile them to the same official bank filing and reporting period."
        ),
    })

    source_period_value = str(source_period or "").strip()
    try:
        source_period_date = date.fromisoformat(source_period_value)
    except (TypeError, ValueError):
        source_period_date = None

    def _period_date(value):
        if value is None:
            return None
        try:
            return date.fromisoformat(str(value).strip()[:10])
        except (TypeError, ValueError):
            return None

    balance_period = _period_date(data.get("latest_balance_period"))
    financial_period = _period_date(data.get("latest_financial_period"))
    period_matches = bool(
        source_period_date
        and balance_period
        and financial_period
        and source_period_date == balance_period == financial_period
    )
    price_period = _period_date(data.get("latest_price_date"))
    fundamental_period = max(
        (period for period in (balance_period, financial_period) if period),
        default=None,
    )
    # Keep the gap signed: a financial reporting period after the market
    # price date is not "fresh" data and must never pass the freshness gate.
    price_fundamental_gap_days = (
        (price_period - fundamental_period).days
        if price_period and fundamental_period else None
    )
    if balance_period and financial_period and balance_period != financial_period:
        checks.append({
            "Check": "Balance sheet vs income statement reporting period",
            "Value": f"{balance_period.isoformat()} vs {financial_period.isoformat()}",
            "Status": "REVIEW REQUIRED",
            "Detail": "RIM inputs must be drawn from aligned reporting periods; investigate mixed-quarter financials.",
        })
    if price_fundamental_gap_days is not None:
        if price_fundamental_gap_days < 0:
            gap_status = "REVIEW REQUIRED"
            gap_detail = "The financial reporting period is later than the market price date; verify the dates and data snapshot."
        elif price_fundamental_gap_days > 150:
            gap_status = "REVIEW REQUIRED"
            gap_detail = "Gap is measured in calendar days; more than 150 days requires review."
        else:
            gap_status = "PASS"
            gap_detail = "Gap is measured in calendar days."
        checks.append({
            "Check": "Market price vs fundamental reporting-period gap",
            "Value": price_fundamental_gap_days,
            "Status": gap_status,
            "Detail": (
                f"Price date={price_period.isoformat()}; "
                f"latest balance/income period={fundamental_period.isoformat()}; "
                f"{gap_detail}"
            ),
        })

    if source_period_value:
        checks.append({
            "Check": "Official filing period vs financial statement periods",
            "Value": source_period_value,
            "Status": "PASS" if period_matches else "REVIEW REQUIRED",
            "Detail": (
                f"Source={source_period_value}; "
                f"balance={balance_period.isoformat() if balance_period else 'unavailable'}; "
                f"income={financial_period.isoformat() if financial_period else 'unavailable'}."
            ),
        })

    source_ok = bool(
        str(source_name or "").strip()
        and source_period_date
        and period_matches
        and source_url_official
        and source_confirmed is True
        and core_fundamentals_verified
    )
    all_ratios = all(entered.get(field) is not None for field in BANK_RATIO_FIELDS)
    core_ok = not missing and equity is not None and equity > 0
    failed_checks = any(
        row.get("Status") in {"REVIEW REQUIRED", "INVALID"}
        for row in checks
    )
    if not core_ok:
        status = "INSUFFICIENT DATA"
    elif source_ok and all_ratios and entered.get("Official reported ROE (%)") is not None and average_equity is not None and average_equity > 0 and not failed_checks:
        status = "VERIFIED"
    else:
        status = "REVIEW REQUIRED"

    notes = []
    if missing:
        notes.append("Missing required fields: " + ", ".join(missing))
    if not source_ok:
        notes.append("To mark VERIFIED, provide a valid HTTPS filing URL, source name, an ISO reporting date matching both app financial statement periods, confirm that you personally checked the filing, and reconcile book equity, net income and shares to that same official filing.")
    if not core_fundamentals_verified:
        notes.append(
            "RIM core inputs have not passed structured filing attestation; VERIFIED is blocked. "
            + " ".join(core_attestation_reasons)
        )
    if source_period_value and not period_matches:
        notes.append("The analyst filing period does not match both the balance-sheet and income-statement periods used by the model; VERIFIED is blocked.")
    if balance_period and financial_period and balance_period != financial_period:
        notes.append(
            "Balance-sheet and income-statement reporting periods do not match; "
            "refresh or reconcile the statements before relying on RIM."
        )
    if price_fundamental_gap_days is not None and price_fundamental_gap_days < 0:
        notes.append(
            "Fundamental reporting period is later than the market price date; "
            "check the reporting dates and data snapshot before relying on valuation."
        )
    elif price_fundamental_gap_days is not None and price_fundamental_gap_days > 150:
        notes.append(
            f"Fundamental data is stale relative to market price: "
            f"{price_fundamental_gap_days} calendar days between price date and "
            "latest balance-sheet/income-statement period. Refresh financial statements before relying on valuation."
        )
    if source_url_value and not source_url_ok:
        notes.append("The filing URL must be a valid HTTPS URL without embedded credentials.")
    elif source_url_value and not source_url_official:
        notes.append("The HTTPS host is not an approved domain for this issuer or an approved regulator domain; VERIFIED is blocked.")
    if failed_checks:
        notes.append("At least one consistency check requires review; VERIFIED status is blocked.")
    if not all_ratios:
        notes.append("NPL gross, CAR, LDR and NIM must all be supplied from the same official reporting period.")
    if entered.get("Official reported ROE (%)") is None:
        notes.append("Official reported ROE is missing; provider ROE alone cannot qualify the bank dataset as VERIFIED.")
    if average_equity is None:
        notes.append("Average equity unavailable; closing-equity ROE is only a proxy.")
    if source_ok:
        notes.append("Source/period entered by analyst; verify the cited filing before treating inputs as authoritative.")

    freshness_status = (
        "PERIOD MISMATCH" if balance_period and financial_period and balance_period != financial_period
        else "FUTURE" if price_fundamental_gap_days is not None and price_fundamental_gap_days < 0
        else "STALE" if price_fundamental_gap_days is not None and price_fundamental_gap_days > 150
        else "CURRENT" if price_fundamental_gap_days is not None
        else "UNKNOWN"
    )

    metadata = source_document_metadata if isinstance(source_document_metadata, dict) else {}
    document_provenance = {
        "sha256": str(metadata.get("document_sha256") or "").strip() or None,
        "pages_read": metadata.get("pages_read") if isinstance(metadata.get("pages_read"), int) else None,
        "retrieved_at_utc": str(metadata.get("retrieved_at_utc") or "").strip() or None,
        "extraction_method": str(metadata.get("extraction_method") or "").strip() or None,
        "document_title": str(metadata.get("document_title") or "").strip() or None,
    }

    return {
        "status": status,
        "checks": checks,
        "fundamental_freshness_status": freshness_status,
        "price_fundamental_gap_days": price_fundamental_gap_days,
        "metrics": entered,
        "source_name": str(source_name or "").strip() or None,
        "source_period": str(source_period or "").strip() or None,
        "source_url": source_url_value or None,
        "document_provenance": document_provenance,
        "source_confirmed": bool(source_confirmed),
        "source_period_matches_financials": period_matches,
        "core_input_provenance": core_input_provenance,
        "core_fundamentals_attestation_valid": core_fundamentals_verified,
        "core_fundamentals_attestation_reasons": core_attestation_reasons,
        "source_url_valid_https": source_url_ok,
        "source_url_official": source_url_official,
        "notes": notes,
        "missing_fields": missing,
        "calculated_roe_pct": (
            net_income / average_equity * 100
            if net_income is not None and average_equity is not None and average_equity > 0
            else net_income / equity * 100
            if net_income is not None and equity is not None and equity > 0
            else None
        ),
        "roe_basis": (
            "Average equity"
            if average_equity is not None and average_equity > 0
            else "Closing equity proxy"
        ),
    }
