"""Link reviewed financial-statement evidence, earnings quality and valuation.

This is a linkage/readiness report, not a blended investment score. Existing
valuation outputs are passed through; no price target or missing value is inferred.
"""
from __future__ import annotations

import math

from peer_valuation import compare_company_to_peers


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _ticker(value):
    return str(value or "").strip().upper().replace(".JK", "").replace("-", ".")


def build_financial_valuation_linkage(
    review_packet: dict | None,
    quality_assessment: dict | None = None,
    reverse_dcf: dict | None = None,
    multistage_dcf: dict | None = None,
    dcf_reconciliation: dict | None = None,
    peer_comparison: dict | None = None,
    peer_selected_ticker: str | None = None,
) -> dict:
    """Link source review, earnings quality and DCF outputs with explicit gates."""
    packet = review_packet if isinstance(review_packet, dict) else {}
    quality = quality_assessment if isinstance(quality_assessment, dict) else {}
    reverse = reverse_dcf if isinstance(reverse_dcf, dict) else {}
    multistage = multistage_dcf if isinstance(multistage_dcf, dict) else {}
    reconciliation = dcf_reconciliation if isinstance(dcf_reconciliation, dict) else {}
    peers = peer_comparison if isinstance(peer_comparison, dict) else {}

    digest = str(packet.get("document_sha256") or "").strip().lower()
    valid_digest = len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
    ticker = _ticker(packet.get("ticker"))
    market = str(packet.get("market") or "").strip().upper()
    identity_available = bool(valid_digest and ticker and market)

    quality_hash = str(quality.get("current_document_sha256") or "").strip().lower()
    quality_linked = bool(identity_available and quality_hash == digest)
    quality_score = _finite(quality.get("score")) if quality_linked else None
    quality_coverage = _finite(quality.get("coverage_pct")) if quality_linked else None

    packet_status = str(packet.get("verification_status") or "UNKNOWN").upper()
    selected_fields = packet.get("approved_fields")
    selected_count = len(selected_fields) if isinstance(selected_fields, dict) else 0
    packet_review_only = packet_status == "REVIEW REQUIRED"

    valuation_available = bool(reverse)
    valuation_identity_match = bool(
        valuation_available
        and _ticker(reverse.get("symbol")) == ticker
        and str(reverse.get("market") or "").strip().upper() == market
        and ticker and market
    )
    model_currency = str(reverse.get("model_currency") or "").strip().upper()
    statement_currency = str(packet.get("currency") or "").strip().upper()
    currency_match = bool(model_currency and statement_currency and model_currency == statement_currency)
    quote_currency = str(reverse.get("quote_currency") or "").strip().upper()
    fx_rate = _finite(reverse.get("fx_rate_quote_per_model"))
    fx_bridge_available = bool(
        model_currency and quote_currency and (
            model_currency == quote_currency and fx_rate is not None and abs(fx_rate - 1.0) <= 1e-9
            or model_currency != quote_currency and fx_rate is not None and fx_rate > 0
        )
    )
    valuation_price = _finite(reverse.get("implied_price")) if valuation_identity_match else None
    market_price = _finite(reverse.get("market_price")) if valuation_identity_match else None

    multistage_available = bool(multistage.get("available"))
    multistage_identity_match = bool(
        multistage_available
        and _ticker(multistage.get("ticker")) == ticker
        and str(multistage.get("market") or "").strip().upper() == market
    )
    reconciliation_available = bool(
        reconciliation and valuation_identity_match and multistage_identity_match
    )
    peer_currency = str(peers.get("currency") or "").strip().upper()
    peer_currency_match = bool(peer_currency and statement_currency and peer_currency == statement_currency)
    peer_summary = None
    peer_ticker_match = bool(
        peers and peer_currency_match and _ticker(peer_selected_ticker) == ticker
        and ticker and peers.get("industry")
    )
    if peer_ticker_match:
        try:
            peer_summary = compare_company_to_peers(peers, ticker)
        except (KeyError, ValueError, TypeError):
            peer_summary = None
    peer_linked = peer_summary is not None

    gates = [
        {"gate": "PDF provenance and company identity", "status": "AVAILABLE" if identity_available else "MISSING / INVALID", "detail": "Document SHA-256, ticker and market are required."},
        {"gate": "Earnings quality linked to same PDF", "status": "LINKED" if quality_linked else "NOT LINKED", "detail": "Quality score is shown only when its document hash matches the review packet."},
        {"gate": "PDF fields remain analyst-review only", "status": "REVIEW REQUIRED" if packet_review_only else "CHECK STATUS", "detail": f"{selected_count} selected fields; analyst selection does not mean independently verified."},
        {"gate": "Reverse DCF company identity", "status": "MATCHED" if valuation_identity_match else ("NOT AVAILABLE" if not valuation_available else "IDENTITY MISMATCH"), "detail": "Ticker and market must match the PDF review packet."},
        {"gate": "Financial statement / DCF model currency", "status": "MATCHED" if currency_match else ("NOT AVAILABLE" if not model_currency or not statement_currency else "CURRENCY DIFFERENCE"), "detail": "No currency conversion is performed by this linkage report."},
        {"gate": "DCF FX bridge", "status": "AVAILABLE" if fx_bridge_available else ("NOT AVAILABLE" if not reverse else "CHECK FX INPUT"), "detail": "A positive FX rate is required when model and quote currencies differ; use 1 when equal."},
        {"gate": "Multi-Stage / Reverse DCF reconciliation", "status": "AVAILABLE" if reconciliation_available else "NOT AVAILABLE", "detail": "Both models and an existing reconciliation must refer to the same company and market."},
        {"gate": "Peer valuation identity and reporting currency", "status": "LINKED" if peer_linked else ("CURRENCY DIFFERENCE" if peers and not peer_currency_match else "NOT LINKED"), "detail": "Peer comparison is reused only when selected ticker matches the PDF ticker and reporting currency matches."},
    ]
    valuation_summary = None
    if valuation_identity_match:
        valuation_summary = {
            "ticker": ticker, "market": market,
            "implied_price": valuation_price, "market_price": market_price,
            "quote_currency": quote_currency or None,
            "model_currency": model_currency or None,
            "fx_rate_quote_per_model": fx_rate,
            "currency_match_with_statement": currency_match,
            "fx_bridge_available": fx_bridge_available,
            "enterprise_value": _finite(reverse.get("enterprise_value")),
            "target_equity_value": _finite(reverse.get("target_equity_value")),
            "implied_fcf_growth_pct": _finite(reverse.get("implied_fcf_growth_pct")),
        }

    return {
        "ticker": ticker or None, "market": market or None,
        "document_sha256": digest if valid_digest else None,
        "identity_available": identity_available,
        "quality_linked": quality_linked,
        "quality_score": quality_score,
        "quality_coverage_pct": quality_coverage,
        "quality_rating": quality.get("rating") if quality_linked else None,
        "selected_pdf_field_count": selected_count,
        "verification_status": "REVIEW REQUIRED" if packet_review_only else packet_status,
        "valuation_identity_match": valuation_identity_match,
        "valuation_summary": valuation_summary,
        "multistage_identity_match": multistage_identity_match,
        "dcf_reconciliation_available": reconciliation_available,
        "dcf_reconciliation": reconciliation if reconciliation_available else None,
        "peer_comparison_linked": peer_linked,
        "peer_comparison_summary": peer_summary,
        "gates": gates,
        "interpretation": (
            "Linkage and evidence-readiness only. Earnings quality, peer valuation and DCF remain separate analyses; "
            "no blended score, automatic target price, buy/sell signal or verification upgrade is produced."
        ),
        "limitations": [
            "A selected PDF field is analyst-approved for review, not independently verified or an audit-certified figure.",
            "Quality assessment is linked only by exact PDF SHA-256; stale or different-document assessments are not reused.",
            "DCF identity is linked only when ticker and market match. Model/statement currency differences are flagged and not silently converted.",
            "Reverse DCF is a market-implied scenario, not an intrinsic target price; Multi-Stage DCF assumptions and reconciliation remain separately inspectable.",
            "Peer medians are linked only when the selected ticker and reporting currency match the PDF packet; peer selection and industry comparability still require analyst review.",
            "This report is not an audit opinion, fairness opinion or investment recommendation.",
        ],
    }
