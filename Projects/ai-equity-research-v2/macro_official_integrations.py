"""Official Indonesia macro releases, economic calendars and quantitative factor sensitivity.

All scraped values are accepted only when the source page exposes an unambiguous
observation. Missing/ambiguous values remain UNAVAILABLE; no proxy is substituted.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import math
import os
import re
from typing import Any

import requests

HTTP_TIMEOUT = 20
BI_SDDS_URL = "https://www.bi.go.id/id/statistik/sdds/default.aspx"
BI_CALENDAR_URL = "https://www.bi.go.id/id/publikasi/kalender/default.aspx"
BPS_PRESS_URL = "https://www.bps.go.id/id/pressrelease.html"
BPS_ARC_URL = "https://www.bps.go.id/id/arc"
FED_FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED_RELEASE_URL = "https://www.federalreserve.gov/data/releaseschedule.htm"
BLS_URL = "https://www.bls.gov/schedule/{year}/"
BEA_URL = "https://www.bea.gov/news/schedule/full"

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self.links: list[tuple[str, str]] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr":
            self._row = []
        elif tag == "a":
            self._anchor_href = attrs.get("href")
            self._anchor_text = []

    def handle_endtag(self, tag):
        if tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None
        elif tag == "a" and self._anchor_href:
            label = " ".join(self._anchor_text).strip()
            if label:
                self.links.append((label, self._anchor_href))
            self._anchor_href = None
            self._anchor_text = []

    def handle_data(self, data):
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        self.text_parts.append(value)
        if self._row is not None:
            self._row.append(value)
        if self._anchor_href is not None:
            self._anchor_text.append(value)


def _get(url: str):
    response = requests.get(
        url, timeout=HTTP_TIMEOUT,
        headers={"User-Agent": "AIEquityResearchV2/1.0 (+official-data-monitor)"},
    )
    response.raise_for_status()
    return response


def _parse_page(html: str) -> _PageParser:
    parser = _PageParser()
    parser.feed(html)
    return parser


def _parse_month_year(value: str):
    match = re.search(r"\b([A-Za-z]{3,9})\s*/\s*(\d{2,4})\b", value)
    if not match:
        return None
    month = MONTHS.get(match.group(1).lower())
    year = int(match.group(2))
    if year < 100:
        year += 2000
    if not month:
        return None
    return date(year, month, 1).isoformat()


def fetch_bi_policy_rate() -> dict:
    """Read the BI 7-day policy-rate observation from BI's official SDDS page."""
    result = {
        "name": "BI-Rate / BI 7-Day Reverse Repo Rate", "value": None,
        "date": None, "unit": "%", "frequency": "Monthly / latest official observation",
        "source": BI_SDDS_URL, "status": "UNAVAILABLE",
    }
    try:
        page = _parse_page(_get(BI_SDDS_URL).text)
        candidates = []
        for row in page.rows:
            joined = " ".join(row)
            normalized = re.sub(r"\s+", " ", joined).lower()
            if "bi 7-day" in normalized and "reverse" in normalized and "repo rate" in normalized:
                candidates.append(joined)
        if not candidates:
            candidates = [
                text for text in page.text_parts
                if "BI 7-day (Reverse) Repo Rate".lower() in text.lower()
            ]
        for candidate in candidates:
            period = _parse_month_year(candidate)
            if not period:
                continue
            match = re.search(r"(?:\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b[A-Za-z]{3,9}/\d{2,4}\b)\s+([0-9]+(?:[.,][0-9]+)?)", candidate)
            if not match:
                continue
            value = float(match.group(1).replace(",", "."))
            if not math.isfinite(value) or not 0 <= value <= 30:
                continue
            result.update({"value": value, "date": period, "status": "VERIFIED"})
            return result
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return result


def _bps_release_candidates(page: _PageParser):
    candidates = []
    for label, href in page.links:
        lowered = label.lower()
        if "inflasi" in lowered or "indeks harga konsumen" in lowered or "consumer price" in lowered:
            if href.startswith("/"):
                href = "https://www.bps.go.id" + href
            elif href.startswith("http://"):
                href = "https://" + href[len("http://"):]
            if href.startswith("https://www.bps.go.id/"):
                candidates.append((label, href))
    return candidates


def _extract_bps_yoy(text: str):
    patterns = [
        r"(?:inflasi|inflation)[^.%]{0,180}?(?:y-on-y|year[- ]on[- ]year|yoy|tahunan)[^0-9%]{0,70}(-?\d+(?:[.,]\d+)?)\s*(?:persen|%)",
        r"(?:y-on-y|year[- ]on[- ]year|yoy)[^0-9%]{0,100}(-?\d+(?:[.,]\d+)?)\s*(?:persen|%)",
        r"(?:sebesar|mencapai)\s+(-?\d+(?:[.,]\d+)?)\s*persen[^.]{0,100}(?:y-on-y|year[- ]on[- ]year|yoy)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I | re.S)
        if match:
            try:
                value = float(match.group(1).replace(",", "."))
                if math.isfinite(value) and -20 <= value <= 100:
                    return value
            except ValueError:
                pass
    return None


def fetch_bps_inflation() -> dict:
    """Read latest unambiguous CPI year-on-year value from BPS official release."""
    result = {
        "name": "Inflasi CPI Indonesia YoY", "value": None, "date": None,
        "unit": "%", "frequency": "Monthly", "source": BPS_PRESS_URL,
        "status": "UNAVAILABLE",
        "api_note": "BPS WebAPI requires a registered API key; official press-release parsing is used as a no-key fallback.",
    }
    try:
        listing = _parse_page(_get(BPS_PRESS_URL).text)
        candidates = _bps_release_candidates(listing)
        for label, url in candidates[:8]:
            try:
                html = _get(url).text
                detail = _parse_page(html)
                text = " ".join(detail.text_parts)
                value = _extract_bps_yoy(text)
                if value is None:
                    continue
                # Prefer the release date in the canonical BPS URL; otherwise keep date unknown.
                date_match = re.search(r"/pressrelease/(\d{4})/(\d{2})/(\d{2})/", url)
                observed = f"{date_match.group(1)}-{date_match.group(2)}-{date_match.group(3)}" if date_match else None
                result.update({
                    "value": value, "date": observed, "source": url,
                    "release_title": label, "status": "VERIFIED",
                })
                return result
            except Exception:
                continue
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return result


def _parse_event_date(text: str, year_hint: int | None = None):
    text = re.sub(r"\s+", " ", text)
    patterns = [
        (r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", "iso"),
        (r"\b([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})\b", "month_day_year"),
        (r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\b", "day_month_year"),
    ]
    for pattern, kind in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        try:
            if kind == "iso":
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if kind == "month_day_year":
                month = MONTHS.get(match.group(1).lower())
                return date(int(match.group(3)), month, int(match.group(2))) if month else None
            month = MONTHS.get(match.group(2).lower())
            return date(int(match.group(3)), month, int(match.group(1))) if month else None
        except ValueError:
            return None
    if year_hint:
        match = re.search(r"\b([A-Za-z]{3,9})\s+(\d{1,2})\b", text)
        if match:
            month = MONTHS.get(match.group(1).lower())
            if month:
                try:
                    return date(year_hint, month, int(match.group(2)))
                except ValueError:
                    return None
    return None


def _parse_event_time(text: str):
    match = re.search(r"\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)\b", text, re.I)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    suffix = match.group(3).lower().replace(".", "")
    if hour < 1 or hour > 12 or minute > 59:
        return None
    hour = hour % 12 + (12 if suffix == "pm" else 0)
    return f"{hour:02d}:{minute:02d}"


def _calendar_rows(html: str, source_name: str, source_url: str, year_hint: int | None = None, timezone_name: str = "UTC"):
    page = _parse_page(html)
    events = []
    seen = set()
    for row in page.rows:
        text = " ".join(row)
        event_date = _parse_event_date(text, year_hint)
        if not event_date:
            continue
        title = re.sub(r"\s+", " ", text).strip()
        if not title or len(title) < 8:
            continue
        event_time = _parse_event_time(text)
        key = (source_name, event_date.isoformat(), title.lower())
        if key in seen:
            continue
        seen.add(key)
        events.append({
            "source_name": source_name, "date": event_date.isoformat(),
            "time": event_time, "timezone": timezone_name,
            "title": title[:240], "source": source_url,
            "status": "CONFIRMED_DATE" if event_time else "CONFIRMED_DATE_TIME_TBC",
        })
    return events


def fetch_official_economic_calendar(year: int | None = None) -> dict:
    """Collect date-bearing rows from official BI, BPS, Fed, BLS and BEA calendars."""
    year = int(year or datetime.now().year)
    sources = [
        ("Bank Indonesia", BI_CALENDAR_URL, "Asia/Jakarta"),
        ("BPS Indonesia", BPS_ARC_URL, "Asia/Jakarta"),
        ("Federal Reserve FOMC", FED_FOMC_URL, "America/New_York"),
        ("Federal Reserve Releases", FED_RELEASE_URL, "America/New_York"),
        ("US BLS", BLS_URL.format(year=year), "America/New_York"),
        ("US BEA", BEA_URL, "America/New_York"),
    ]
    events, errors = [], []
    for name, url, tz_name in sources:
        try:
            html = _get(url).text
            events.extend(_calendar_rows(html, name, url, year, tz_name))
        except Exception as exc:
            errors.append({"source": name, "error": f"{type(exc).__name__}: {str(exc)[:140]}", "url": url})
    unique = {}
    for event in events:
        key = (event["source_name"], event["date"], event["title"])
        unique[key] = event
    ordered = sorted(unique.values(), key=lambda item: (item["date"], item["time"] or "23:59", item["source_name"]))
    return {
        "events": ordered, "errors": errors, "year": year,
        "sources_checked": len(sources), "source_count": len({item["source_name"] for item in ordered}),
        "status": "OK" if ordered else "NO_EVENTS_PARSED",
    }


def upcoming_calendar_alerts(calendar: dict, now: datetime | None = None, hours: int = 24) -> list[dict]:
    """Return events inside the next N hours; date-only events use a conservative all-day window."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    end = now + timedelta(hours=max(1, int(hours)))
    alerts = []
    for event in calendar.get("events", []):
        try:
            event_day = date.fromisoformat(event["date"])
            # When source omits a release time, alert on the local calendar day before it starts.
            if event.get("time"):
                from zoneinfo import ZoneInfo
                local_dt = datetime.combine(event_day, datetime.strptime(event["time"], "%H:%M").time(), ZoneInfo(event["timezone"]))
                event_dt = local_dt.astimezone(timezone.utc)
            else:
                from zoneinfo import ZoneInfo
                event_dt = datetime.combine(event_day, datetime.strptime("09:00", "%H:%M").time(), ZoneInfo(event["timezone"])).astimezone(timezone.utc)
            if now <= event_dt <= end:
                alerts.append({
                    "key": f"calendar:{event['source_name']}:{event['date']}:{event['title']}",
                    "title": event["title"], "date": event["date"], "time": event.get("time"),
                    "timezone": event["timezone"], "source": event["source"],
                    "kind": "ECONOMIC CALENDAR",
                })
        except Exception:
            continue
    return alerts


def estimate_factor_sensitivity(asset_returns, factor_returns, min_observations: int = 60) -> dict:
    """OLS factor loadings; associations are descriptive and not causal forecasts."""
    import numpy as np
    import pandas as pd

    if not isinstance(asset_returns, pd.Series) or not isinstance(factor_returns, pd.DataFrame):
        raise TypeError("asset_returns must be Series and factor_returns must be DataFrame")
    frame = pd.concat([asset_returns.rename("asset"), factor_returns], axis=1)
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if frame.shape[1] < 2 or len(frame) < int(min_observations):
        return {"status": "INSUFFICIENT_DATA", "observations": int(len(frame)), "r_squared": None, "betas": {}}
    y = pd.to_numeric(frame["asset"], errors="coerce").to_numpy(dtype=float)
    x_frame = frame.drop(columns=["asset"]).apply(pd.to_numeric, errors="coerce")
    x = x_frame.to_numpy(dtype=float)
    if not np.isfinite(y).all() or not np.isfinite(x).all():
        return {"status": "INSUFFICIENT_DATA", "observations": int(len(frame)), "r_squared": None, "betas": {}}
    design = np.column_stack([np.ones(len(x)), x])
    coefficients, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    if rank < design.shape[1]:
        return {"status": "COLLINEAR_FACTORS", "observations": int(len(frame)), "r_squared": None, "betas": {}}
    fitted = design @ coefficients
    residual = y - fitted
    total = float(((y - y.mean()) ** 2).sum())
    r_squared = 1 - float((residual ** 2).sum()) / total if total > 0 else None
    return {
        "status": "ESTIMATED", "observations": int(len(frame)),
        "r_squared": float(r_squared) if r_squared is not None else None,
        "alpha_daily": float(coefficients[0]),
        "betas": {str(name): float(coefficients[index + 1]) for index, name in enumerate(x_frame.columns)},
        "method": "OLS daily returns with intercept; complete-case observations",
        "caveat": "Historical association only; not causal and not a forecast. Results depend on sample window, regime and factor collinearity.",
    }


def fetch_ticker_factor_sensitivity(tickers: list[str], market_by_ticker: dict[str, str] | None = None, period: str = "2y", min_observations: int = 60) -> list[dict]:
    """Estimate stock return sensitivity to USD/IDR, Treasury, gold and oil daily factors."""
    import pandas as pd
    import yfinance as yf

    factors = {
        "USD_IDR_pct": "IDR=X",
        "US10Y_change_pp": "^TNX",
        "Gold_pct": "GC=F",
        "WTI_pct": "CL=F",
    }
    symbols = list(dict.fromkeys([*tickers, *factors.values()]))
    try:
        raw = yf.download(symbols, period=period, interval="1d", auto_adjust=True, progress=False, threads=True, group_by="ticker")
    except Exception as exc:
        return [{"ticker": ticker, "status": "DATA_ERROR", "error": f"{type(exc).__name__}: {str(exc)[:140]}"} for ticker in tickers]
    close = {}
    for symbol in symbols:
        try:
            if hasattr(raw.columns, "nlevels") and raw.columns.nlevels > 1:
                frame = raw[symbol] if symbol in raw.columns.get_level_values(0) else raw.xs(symbol, axis=1, level=1)
            else:
                frame = raw
            series = frame["Close"]
            if getattr(series, "ndim", 1) > 1:
                series = series.iloc[:, 0]
            close[symbol] = pd.to_numeric(series, errors="coerce")
        except Exception:
            continue
    factor_data = pd.DataFrame(index=raw.index if raw is not None and not raw.empty else None)
    for name, symbol in factors.items():
        if symbol not in close:
            continue
        if name == "US10Y_change_pp":
            factor_data[name] = close[symbol].diff()
        else:
            factor_data[name] = close[symbol].pct_change() * 100
    output = []
    for ticker in tickers:
        if ticker not in close:
            output.append({"ticker": ticker, "status": "NO_ASSET_DATA", "observations": 0, "betas": {}})
            continue
        asset = close[ticker].pct_change() * 100
        result = estimate_factor_sensitivity(asset, factor_data, min_observations)
        output.append({"ticker": ticker, "market": (market_by_ticker or {}).get(ticker), **result})
    return output

def build_calendar_alert_message(alerts: list[dict]) -> str:
    lines = ["AI EQUITY RESEARCH V2 · UPCOMING OFFICIAL ECONOMIC EVENTS",
             "Pengingat berdasarkan kalender resmi; waktu TBC tidak diperkirakan."]
    for event in alerts[:20]:
        when = event["date"] + (f" {event['time']} {event['timezone']}" if event.get("time") else f" · time TBC ({event['timezone']})")
        lines.extend(["", f"[{event['kind']}] {when}", event["title"], event["source"]])
    return "\n".join(lines)
