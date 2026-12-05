"""Fail-closed governance assessment for institutional portfolio risk diagnostics.

This module does not calculate risk and does not authorize trades. It evaluates the
quality/completeness of outputs from the existing institutional_risk engine and
produces a human-review status. Missing or partial evidence never receives a pass.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import pandas as pd


def evaluate_risk_governance(
    risk_result: Mapping,
    *,
    minimum_coverage_pct: float = 99.99,
    minimum_observations: int = 60,
) -> dict:
    """Assess whether existing risk diagnostics are sufficiently complete for review.

    Status values:
      - NOT_ASSESSED: required diagnostics are missing or malformed.
      - REVIEW_REQUIRED: data coverage/history is insufficient or unknown.
      - RISK_LIMIT_BREACH: one or more configured limits were breached.
      - READY_FOR_HUMAN_REVIEW: complete metrics and no reported limit breach.

    READY_FOR_HUMAN_REVIEW is not investment approval, a trade authorization, or
    a guarantee that the configured risk limits are appropriate.
    """
    try:
        coverage_floor = float(minimum_coverage_pct)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("minimum_coverage_pct harus numerik dan finite.") from exc
    if not math.isfinite(coverage_floor) or not 0 < coverage_floor <= 100:
        raise ValueError("minimum_coverage_pct harus berada di atas 0 sampai 100.")
    if (
        isinstance(minimum_observations, bool)
        or not isinstance(minimum_observations, int)
        or minimum_observations < 2
    ):
        raise ValueError("minimum_observations harus integer minimal 2.")

    if not isinstance(risk_result, Mapping):
        return _result("NOT_ASSESSED", ["Hasil institutional risk tidak tersedia atau formatnya tidak valid."], 0, 0)

    risk = risk_result.get("risk")
    breaches = risk_result.get("limit_breaches")
    if not isinstance(risk, pd.DataFrame) or risk.empty:
        return _result("NOT_ASSESSED", ["Tabel metrik risiko tidak tersedia."], 0, 0)
    if not isinstance(breaches, pd.DataFrame):
        return _result("NOT_ASSESSED", ["Tabel pelanggaran risk limit tidak tersedia."], 0, len(risk))

    required = {"Coverage %", "Observations", "Status"}
    if not required.issubset(risk.columns):
        missing = sorted(required - set(risk.columns))
        return _result("NOT_ASSESSED", [f"Kolom bukti risiko tidak lengkap: {missing}."], 0, len(risk))

    issues: list[str] = []
    complete_rows = 0
    for row in risk.to_dict("records"):
        currency = str(row.get("Currency") or "UNKNOWN")
        try:
            coverage = float(row["Coverage %"])
            observations = int(row["Observations"])
        except (TypeError, ValueError, OverflowError):
            issues.append(f"{currency}: coverage atau jumlah observasi tidak valid.")
            continue
        if not math.isfinite(coverage) or not 0 <= coverage <= 100:
            issues.append(f"{currency}: coverage tidak valid.")
            continue
        if coverage < coverage_floor:
            issues.append(f"{currency}: coverage {coverage:.2f}% di bawah minimum {coverage_floor:.2f}%.")
        if observations < minimum_observations:
            issues.append(f"{currency}: hanya {observations} observasi; minimum {minimum_observations}.")
        if str(row.get("Status", "")).upper() != "COMPLETE":
            issues.append(f"{currency}: status data {row.get('Status') or 'UNKNOWN'}.")
        else:
            complete_rows += 1

        # A COMPLETE label alone is insufficient: every core risk metric must be finite.
        for metric in (
            "Historical VaR %", "Historical ES %", "Parametric VaR %",
            "Annualized volatility %", "Max drawdown %",
        ):
            if metric not in risk.columns:
                issues.append(f"{currency}: metrik {metric} tidak tersedia.")
                continue
            try:
                value = float(row[metric])
            except (TypeError, ValueError, OverflowError):
                issues.append(f"{currency}: metrik {metric} belum tersedia.")
                continue
            if not math.isfinite(value):
                issues.append(f"{currency}: metrik {metric} tidak finite.")

    if issues:
        return _result("REVIEW_REQUIRED", issues, complete_rows, len(risk))

    if not breaches.empty:
        breach_count = len(breaches)
        return _result(
            "RISK_LIMIT_BREACH",
            [f"Terdapat {breach_count} pelanggaran terhadap risk limit yang dikonfigurasi."],
            complete_rows,
            len(risk),
            breach_count,
        )

    return _result(
        "READY_FOR_HUMAN_REVIEW",
        ["Data risiko memenuhi pemeriksaan kelengkapan dan tidak ada breach pada limit yang dikonfigurasi."],
        complete_rows,
        len(risk),
        0,
    )


def _result(
    status: str,
    reasons: list[str],
    complete_currencies: int,
    total_currencies: int,
    breach_count: int = 0,
) -> dict:
    return {
        "status": status,
        "eligible_for_human_review": status == "READY_FOR_HUMAN_REVIEW",
        "risk_clearance": False,
        "trade_authorized": False,
        "complete_currencies": int(complete_currencies),
        "total_currencies": int(total_currencies),
        "breach_count": int(breach_count),
        "reasons": list(reasons),
        "disclaimer": (
            "Status ini hanya gerbang kualitas data untuk tinjauan manusia. "
            "Bukan persetujuan investasi, risk clearance, atau otorisasi transaksi."
        ),
    }
