import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import macro_official_integrations as macro


def test_parse_bi_rate_from_official_sdds_table(monkeypatch):
    html = """
    <table><tr><td>BI 7-day (Reverse) Repo Rate</td><td>Percent per annum</td>
    <td>September/26</td><td>5.75</td></tr></table>
    """
    class Response:
        text = html
        def raise_for_status(self): pass
    monkeypatch.setattr(macro, "_get", lambda url: Response())
    result = macro.fetch_bi_policy_rate()
    assert result["status"] == "VERIFIED"
    assert result["value"] == 5.75
    assert result["date"] == "2026-09-01"


def test_bps_yoy_parser_requires_explicit_yoy_context():
    assert macro._extract_bps_yoy("Inflasi year-on-year (y-on-y) sebesar 2,86 persen.") == 2.86
    assert macro._extract_bps_yoy("Inflasi month-to-month sebesar 0,3 persen.") is None


def test_bps_inflation_reads_only_latest_explicit_official_yoy_release(monkeypatch):
    listing = """<a href="/id/pressrelease/2026/11/03/1234/inflasi-oktober-2026.html">Inflasi Oktober 2026</a>"""
    detail = """<html><body>Inflasi year-on-year (y-on-y) sebesar 2,72 persen.</body></html>"""
    class Response:
        def __init__(self, text): self.text = text
        def raise_for_status(self): pass
    calls = []
    def fake_get(url):
        calls.append(url)
        return Response(listing if len(calls) == 1 else detail)
    monkeypatch.setattr(macro, "_get", fake_get)
    result = macro.fetch_bps_inflation()
    assert result["status"] == "VERIFIED"
    assert result["value"] == 2.72
    assert result["date"] == "2026-11-03"
    assert "bps.go.id" in result["source"]


def test_official_calendar_parser_extracts_date_time_and_timezone():
    html = """
    <table><tr><td>Tuesday, December 01, 2026</td><td>10:00 AM</td>
    <td>Consumer Price Index release</td></tr></table>
    """
    events = macro._calendar_rows(html, "US BLS", "https://www.bls.gov/schedule/2026/", 2026, "America/New_York")
    assert len(events) == 1
    assert events[0]["date"] == "2026-12-01"
    assert events[0]["time"] == "10:00"
    assert events[0]["timezone"] == "America/New_York"


def test_upcoming_calendar_alerts_handles_date_only_event_as_9am_local():
    calendar = {"events": [{
        "source_name": "BPS", "date": "2026-12-01", "time": None,
        "timezone": "Asia/Jakarta", "title": "Inflasi November", "source": "https://bps.go.id",
    }]}
    now = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    alerts = macro.upcoming_calendar_alerts(calendar, now=now, hours=24)
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "ECONOMIC CALENDAR"


def test_factor_sensitivity_recovers_known_beta():
    index = pd.date_range("2025-01-01", periods=120, freq="B")
    factor = np.linspace(-1.0, 1.0, len(index))
    factors = pd.DataFrame({"USD_IDR_pct": factor}, index=index)
    asset = pd.Series(0.15 + 1.7 * factor, index=index)
    result = macro.estimate_factor_sensitivity(asset, factors, min_observations=60)
    assert result["status"] == "ESTIMATED"
    assert result["observations"] == 120
    assert abs(result["betas"]["USD_IDR_pct"] - 1.7) < 1e-8
    assert result["r_squared"] > 0.999999


def test_factor_sensitivity_flags_insufficient_data():
    index = pd.date_range("2026-01-01", periods=20, freq="B")
    asset = pd.Series(np.arange(20, dtype=float), index=index)
    factors = pd.DataFrame({"gold": np.arange(20, dtype=float)}, index=index)
    result = macro.estimate_factor_sensitivity(asset, factors, min_observations=60)
    assert result["status"] == "INSUFFICIENT_DATA"
