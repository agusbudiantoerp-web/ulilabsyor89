"""Additive fund-level governance controls around existing portfolio and research engines.

This module validates supplied engine outputs and operator inputs. It does not price
assets, execute trades, calculate tax, or grant investment/trading authority.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime


def _finite(value, label: str, *, minimum=None, allow_zero=True) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} harus berupa angka finite.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} harus berupa angka finite.") from exc
    if not math.isfinite(number) or (minimum is not None and number < minimum) or (not allow_zero and number <= 0):
        raise ValueError(f"{label} di luar rentang yang diizinkan.")
    return number


def _records(items, label):
    # Accept record-oriented DataFrames returned by existing portfolio engines.
    if hasattr(items, "to_dict") and callable(items.to_dict):
        try:
            items = items.to_dict("records")
        except (TypeError, ValueError):
            raise ValueError(f"{label} DataFrame tidak dapat dikonversi menjadi record.") from None
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        raise ValueError(f"{label} harus berupa daftar record atau DataFrame.")
    if any(not isinstance(item, Mapping) for item in items):
        raise ValueError(f"Setiap item {label} harus berupa mapping.")
    return list(items)


def _date(value, label):
    try:
        parsed = date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa tanggal ISO YYYY-MM-DD.") from None
    return parsed


def evaluate_portfolio_limits(positions, nav, limits=None):
    """Check position/sector/cash concentration from marked position values."""
    rows = _records(positions, "positions")
    if not rows:
        raise ValueError("Snapshot posisi kosong; risk limits tidak dapat dinilai.")
    nav_value = _finite(nav, "NAV", minimum=0, allow_zero=False)
    limits = dict(limits or {})
    max_position = _finite(limits.get("max_position_pct", 20), "max_position_pct", minimum=0)
    max_sector = _finite(limits.get("max_sector_pct", 35), "max_sector_pct", minimum=0)
    min_cash = _finite(limits.get("min_cash_pct", 0), "min_cash_pct", minimum=0)
    if max_position > 100 or max_sector > 100 or min_cash > 100:
        raise ValueError("Batas persentase harus berada pada 0–100.")
    exposures, sectors, cash_value = {}, defaultdict(float), 0.0
    for row in rows:
        ticker = str(row.get("ticker", "")).strip().upper()
        if not ticker:
            raise ValueError("Ticker posisi wajib diisi.")
        value = _finite(row.get("market_value"), f"market_value {ticker}", minimum=0)
        kind = str(row.get("asset_type", "EQUITY")).strip().upper()
        sector = str(row.get("sector", "UNCLASSIFIED")).strip() or "UNCLASSIFIED"
        if kind == "CASH":
            cash_value += value
            continue
        exposures[ticker] = exposures.get(ticker, 0.0) + value
        sectors[sector] += value
    breaches = []
    for ticker, value in sorted(exposures.items()):
        weight = value / nav_value * 100
        if weight > max_position + 1e-9:
            breaches.append({"type": "POSITION_LIMIT", "key": ticker, "observed_pct": weight, "limit_pct": max_position})
    for sector, value in sorted(sectors.items()):
        weight = value / nav_value * 100
        if weight > max_sector + 1e-9:
            breaches.append({"type": "SECTOR_LIMIT", "key": sector, "observed_pct": weight, "limit_pct": max_sector})
    cash_pct = cash_value / nav_value * 100
    total_assets = sum(exposures.values()) + cash_value
    if total_assets > nav_value + max(1e-8, nav_value * 1e-9):
        breaches.append({"type": "ASSET_VALUE_EXCEEDS_NAV", "key": "TOTAL", "observed_amount": total_assets, "nav": nav_value})
    if cash_pct + 1e-9 < min_cash:
        breaches.append({"type": "MINIMUM_CASH", "key": "CASH", "observed_pct": cash_pct, "limit_pct": min_cash})
    invested_pct = sum(exposures.values()) / nav_value * 100
    return {
        "status": "LIMIT_BREACH" if breaches else "WITHIN_CONFIGURED_LIMITS",
        "nav": nav_value, "gross_position_value": sum(exposures.values()),
        "invested_pct_of_nav": invested_pct, "cash_pct_of_nav": cash_pct,
        "position_weights_pct": {k: v / nav_value * 100 for k, v in sorted(exposures.items())},
        "sector_weights_pct": {k: v / nav_value * 100 for k, v in sorted(sectors.items())},
        "breaches": breaches, "breach_count": len(breaches),
        "trade_authorized": False,
    }


def evaluate_capital_allocation(allocations, available_capital, *, max_single_allocation_pct=25.0):
    """Validate a proposed allocation budget; never submits or approves orders."""
    rows = _records(allocations, "allocations")
    capital = _finite(available_capital, "available_capital", minimum=0)
    if capital <= 0:
        raise ValueError("available_capital harus lebih besar dari nol.")
    maximum = _finite(max_single_allocation_pct, "max_single_allocation_pct", minimum=0)
    if maximum > 100:
        raise ValueError("max_single_allocation_pct harus <= 100.")
    seen, total, breaches = set(), 0.0, []
    normalized = []
    for row in rows:
        key = str(row.get("allocation_id", row.get("ticker", ""))).strip().upper()
        if not key or key in seen:
            raise ValueError("allocation_id/ticker wajib unik dan tidak kosong.")
        seen.add(key)
        amount = _finite(row.get("amount"), f"allocation {key}", minimum=0)
        weight = amount / capital * 100
        total += amount
        normalized.append({"allocation_id": key, "amount": amount, "capital_pct": weight})
        if weight > maximum + 1e-9:
            breaches.append({"type": "SINGLE_ALLOCATION_LIMIT", "key": key, "observed_pct": weight, "limit_pct": maximum})
    if total > capital + 1e-8:
        breaches.append({"type": "BUDGET_OVERALLOCATION", "key": "TOTAL", "observed_amount": total, "available_capital": capital})
    if not rows:
        return {
            "status": "INSUFFICIENT_DATA",
            "available_capital": capital, "proposed_total": 0.0,
            "unallocated_capital": capital, "allocations": [],
            "breaches": [], "issues": ["Belum ada usulan alokasi untuk dievaluasi."],
            "trade_authorized": False,
        }
    return {
        "status": "REVIEW_REQUIRED" if breaches else "BUDGET_WITHIN_LIMITS",
        "available_capital": capital, "proposed_total": total,
        "unallocated_capital": capital - total, "allocations": normalized,
        "breaches": breaches, "trade_authorized": False,
    }


def reconcile_nav(*, opening_nav, contributions, withdrawals, realized_pnl,
                  unrealized_pnl, income, fees, taxes, reported_closing_nav,
                  tolerance_amount=1.0, currency=None, source_complete=True):
    """Bridge opening NAV to closing NAV and compare with reported NAV."""
    opening = _finite(opening_nav, "opening_nav", minimum=0)
    closing = _finite(reported_closing_nav, "reported_closing_nav", minimum=0)
    flows = {
        "contributions": _finite(contributions, "contributions", minimum=0),
        "withdrawals": _finite(withdrawals, "withdrawals", minimum=0),
        "realized_pnl": _finite(realized_pnl, "realized_pnl"),
        "unrealized_pnl": _finite(unrealized_pnl, "unrealized_pnl"),
        "income": _finite(income, "income"),
        "fees": _finite(fees, "fees", minimum=0),
        "taxes": _finite(taxes, "taxes", minimum=0),
    }
    tolerance = _finite(tolerance_amount, "tolerance_amount", minimum=0)
    calculated = opening + flows["contributions"] - flows["withdrawals"] + flows["realized_pnl"] + flows["unrealized_pnl"] + flows["income"] - flows["fees"] - flows["taxes"]
    difference = closing - calculated
    complete = source_complete is True and bool(currency and str(currency).strip())
    nonnegative_bridge = calculated >= 0
    matched = complete and nonnegative_bridge and abs(difference) <= tolerance
    return {
        "status": "RECONCILED" if matched else ("REVIEW_REQUIRED" if complete else "INSUFFICIENT_SOURCE_DATA"),
        "currency": str(currency).strip().upper() if currency else None,
        "opening_nav": opening, "calculated_closing_nav": calculated,
        "reported_closing_nav": closing, "difference": difference,
        "tolerance_amount": tolerance, "bridge": flows,
        "source_complete": complete, "nav_reconciled": matched,
        "bridge_nonnegative": nonnegative_bridge,
        "issues": [] if nonnegative_bridge else ["Calculated closing NAV is negative; reconciliation cannot pass."],
        "limitations": "Internal NAV bridge only; not custodian-confirmed, audited financial statements, or statutory fund accounts.",
    }


def evaluate_walk_forward(folds, *, minimum_folds=3, minimum_oos_observations=20,
                          minimum_positive_fold_ratio=0.5):
    """Review walk-forward fold chronology and out-of-sample evidence."""
    rows = _records(folds, "folds")
    if isinstance(minimum_folds, bool) or not isinstance(minimum_folds, int) or minimum_folds < 2:
        raise ValueError("minimum_folds harus integer >= 2.")
    if isinstance(minimum_oos_observations, bool) or not isinstance(minimum_oos_observations, int) or minimum_oos_observations < 1:
        raise ValueError("minimum_oos_observations harus integer positif.")
    ratio_floor = _finite(minimum_positive_fold_ratio, "minimum_positive_fold_ratio", minimum=0)
    if ratio_floor > 1:
        raise ValueError("minimum_positive_fold_ratio harus 0–1.")
    issues, positive, observations, oos_returns = [], 0, 0, []
    previous_test_end = None
    for index, row in enumerate(rows, start=1):
        train_end = _date(row.get("train_end"), f"fold {index} train_end")
        test_start = _date(row.get("test_start"), f"fold {index} test_start")
        test_end = _date(row.get("test_end"), f"fold {index} test_end")
        if train_end >= test_start:
            issues.append(f"Fold {index}: temporal leakage/overlap (train_end must precede test_start).")
        if test_end < test_start:
            issues.append(f"Fold {index}: test_end must be on or after test_start.")
        if index > 1 and test_start <= previous_test_end:
            issues.append(f"Fold {index}: out-of-sample test window overlaps or is not chronological.")
        previous_test_end = test_end
        count = row.get("oos_observations", 0)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Fold {index}: oos_observations harus integer >= 0.")
        observations += count
        ret = _finite(row.get("oos_return_pct"), f"Fold {index} oos_return_pct")
        oos_returns.append(ret)
        positive += int(ret > 0)
        if row.get("transaction_costs_included") is not True:
            issues.append(f"Fold {index}: transaction costs not confirmed.")
        if row.get("point_in_time_data") is not True:
            issues.append(f"Fold {index}: point-in-time data not confirmed.")
        if row.get("universe_bias_reviewed") is not True:
            issues.append(f"Fold {index}: universe/survivorship bias review missing.")
    if len(rows) < minimum_folds:
        issues.append(f"Insufficient folds: {len(rows)} < {minimum_folds}.")
    if observations < minimum_oos_observations:
        issues.append(f"Insufficient OOS observations: {observations} < {minimum_oos_observations}.")
    positive_ratio = positive / len(rows) if rows else 0.0
    if rows and positive_ratio < ratio_floor:
        issues.append(f"Positive OOS fold ratio {positive_ratio:.3f} below {ratio_floor:.3f}.")
    return {
        "status": "REVIEW_REQUIRED" if issues else "VALIDATION_EVIDENCE_COMPLETE",
        "fold_count": len(rows), "oos_observations": observations,
        "positive_fold_ratio": positive_ratio, "oos_returns_pct": oos_returns,
        "issues": issues, "strategy_approved": False,
        "note": "Evidence completeness is not proof of future profitability or approval to deploy capital.",
    }


def calculate_performance_attribution(periods, *, periods_per_year=252):
    """Calculate simple-period active return, tracking error and information ratio."""
    rows = _records(periods, "periods")
    if not rows:
        return {"status": "INSUFFICIENT_DATA", "period_count": 0, "attribution": [], "information_ratio": None}
    if isinstance(periods_per_year, bool) or not isinstance(periods_per_year, int) or periods_per_year < 1:
        raise ValueError("periods_per_year harus integer positif.")
    attribution, active = [], []
    for index, row in enumerate(rows, start=1):
        portfolio = _finite(row.get("portfolio_return_pct"), f"period {index} portfolio_return_pct")
        benchmark = _finite(row.get("benchmark_return_pct"), f"period {index} benchmark_return_pct")
        active_return = portfolio - benchmark
        active.append(active_return)
        attribution.append({"period": str(row.get("period", index)), "portfolio_return_pct": portfolio,
                            "benchmark_return_pct": benchmark, "active_return_pct": active_return})
    avg_active = statistics.mean(active)
    tracking_error = statistics.stdev(active) * math.sqrt(periods_per_year) if len(active) > 1 else None
    annualized_active = avg_active * periods_per_year
    information_ratio = annualized_active / tracking_error if tracking_error and tracking_error > 0 else None
    return {
        "status": "CALCULATED_INDICATIVE", "period_count": len(rows),
        "average_active_return_pct": avg_active, "annualized_active_return_pct": annualized_active,
        "annualized_tracking_error_pct": tracking_error,
        "information_ratio": information_ratio, "attribution": attribution,
        "limitations": "Arithmetic periodic attribution only; not Brinson attribution, TWR, or money-weighted return.",
    }


def evaluate_institutional_report(*, sections, as_of_date, currency, source_lineage,
                                  nav_result, risk_result, audit_result, unresolved_exceptions=0):
    """Assess whether a report pack has minimum governance evidence for human review."""
    required = {"executive_summary", "portfolio", "valuation", "risk", "performance",
                "nav_reconciliation", "data_quality", "audit_trail", "disclosures"}
    supplied = {str(item).strip().lower() for item in sections or []}
    missing = sorted(required - supplied)
    try:
        _date(as_of_date, "as_of_date")
    except ValueError:
        missing.append("valid_as_of_date")
    if not currency or not str(currency).strip():
        missing.append("reporting_currency")
    if not isinstance(source_lineage, Sequence) or isinstance(source_lineage, (str, bytes)) or not source_lineage:
        missing.append("source_lineage")
    if not isinstance(nav_result, Mapping) or nav_result.get("status") != "RECONCILED":
        missing.append("reconciled_nav")
    if not isinstance(risk_result, Mapping) or risk_result.get("status") != "READY_FOR_HUMAN_REVIEW":
        missing.append("risk_review")
    if (not isinstance(audit_result, Mapping)
            or audit_result.get("valid") is not True
            or isinstance(audit_result.get("checked_events"), bool)
            or not isinstance(audit_result.get("checked_events"), int)
            or audit_result.get("checked_events", 0) < 1):
        missing.append("valid_nonempty_audit_chain")
    if isinstance(unresolved_exceptions, bool) or not isinstance(unresolved_exceptions, int) or unresolved_exceptions < 0:
        raise ValueError("unresolved_exceptions harus integer >= 0.")
    if unresolved_exceptions:
        missing.append("unresolved_exceptions")
    return {
        "status": "READY_FOR_HUMAN_REVIEW" if not missing else "REVIEW_REQUIRED",
        "missing_requirements": sorted(set(missing)),
        "reporting_currency": str(currency).strip().upper() if currency else None,
        "as_of_date": str(as_of_date), "human_review_required": True,
        "report_release_authorized": False,
    }


def evaluate_operational_controls(*, audit_result, maker_checker_complete,
                                  data_freshness_ok, backup_verified,
                                  access_review_complete, unresolved_incidents=0):
    """Fail-closed operational control assessment; no privileged action is performed."""
    issues = []
    if (not isinstance(audit_result, Mapping)
            or audit_result.get("valid") is not True
            or isinstance(audit_result.get("checked_events"), bool)
            or not isinstance(audit_result.get("checked_events"), int)
            or audit_result.get("checked_events", 0) < 1):
        issues.append("Audit hash chain is missing, invalid, or contains no verified events.")
    for key, label in (
        (maker_checker_complete, "Maker-checker evidence incomplete."),
        (data_freshness_ok, "Data freshness check failed or is missing."),
        (backup_verified, "Backup verification missing."),
        (access_review_complete, "Access review incomplete."),
    ):
        if key is not True:
            issues.append(label)
    if isinstance(unresolved_incidents, bool) or not isinstance(unresolved_incidents, int) or unresolved_incidents < 0:
        raise ValueError("unresolved_incidents harus integer >= 0.")
    if unresolved_incidents:
        issues.append(f"{unresolved_incidents} unresolved operational incident(s).")
    return {
        "status": "CONTROLS_EVIDENCE_COMPLETE" if not issues else "CONTROL_GAPS",
        "issues": issues, "incident_count": unresolved_incidents,
        "privileged_actions_authorized": False,
    }


def build_fund_governance_packet(*, positions, nav, position_limits, allocations,
                                 available_capital, nav_bridge, walk_forward_folds,
                                 performance_periods, report_inputs, operations_inputs,
                                 risk_governance_result):
    """Compose the six governance domains without mutating underlying engine outputs."""
    portfolio = evaluate_portfolio_limits(positions, nav, position_limits)
    capital = evaluate_capital_allocation(allocations, available_capital)
    nav_result = reconcile_nav(**dict(nav_bridge))
    walk_forward = evaluate_walk_forward(walk_forward_folds)
    performance = calculate_performance_attribution(performance_periods)
    operations = evaluate_operational_controls(**dict(operations_inputs))
    report = evaluate_institutional_report(
        **dict(report_inputs), nav_result=nav_result,
        risk_result=dict(risk_governance_result or {}),
        audit_result=dict(operations_inputs.get("audit_result") or {}),
    )
    return {
        "portfolio_limits": portfolio, "capital_allocation": capital,
        "nav_reconciliation": nav_result, "walk_forward": walk_forward,
        "performance_attribution": performance, "institutional_report": report,
        "operational_controls": operations,
        "overall_status": "REVIEW_REQUIRED",
        "investment_authorized": False, "trade_authorized": False,
        "disclaimer": "Analisis AI hanya interpretasi atas data sumber; verifikasi angka dan jangan jadikan satu-satunya dasar keputusan.",
    }
