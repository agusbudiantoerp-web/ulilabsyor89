import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from macro_global_intelligence import (
    classify_news, build_research_report, telegram_settings,
    COMMODITY_CATALOG, GLOBAL_INDEX_CATALOG, FX_CATALOG, PINK_SHEET_COLUMNS,
    build_smart_alerts, build_smart_alert_message,
)


def test_classify_news_maps_rates_to_banks():
    item = classify_news({"title": "Bank Indonesia mempertahankan suku bunga", "summary": "", "url": "https://example.com"})
    assert "Perbankan & Keuangan" in item["sectors"]
    assert "BBCA.JK" in item["tickers"]


def test_report_includes_sources_scenarios_and_caveats():
    report = build_research_report(
        [{"title": "Global inflation update", "url": "https://example.com", "source": "Example"}],
        {"market": [], "commodities": [], "indices": [], "fx": []},
    )
    assert "https://example.com" in report
    assert "BULL / BASE / BEAR SCENARIOS" in report
    assert "not verified causal" in report


def test_telegram_requires_allowlist():
    token, allowed = telegram_settings({"telegram": {"bot_token": "dummy", "allowed_chat_ids": []}})
    assert token == "dummy" and not allowed


def test_telegram_secret_allowlist_parses():
    token, allowed = telegram_settings({"telegram": {"bot_token": "dummy", "allowed_chat_ids": [-100123, 456]}})
    assert token == "dummy" and allowed == {"-100123", "456"}


def test_cross_asset_catalogs_cover_requested_markets():
    commodity_names = {item["name"] for item in COMMODITY_CATALOG}
    benchmark_names = set(PINK_SHEET_COLUMNS)
    assert {"Gold", "Silver", "Copper"} <= commodity_names
    assert {"Coal Australia", "Nickel", "Tin", "Palm Oil (CPO)", "Silver"} <= benchmark_names
    index_names = {item["name"] for item in GLOBAL_INDEX_CATALOG}
    assert {"IHSG / IDX Composite", "S&P 500", "Nasdaq Composite", "Nikkei 225", "Hang Seng"} <= index_names
    fx_names = {item["name"] for item in FX_CATALOG}
    assert {"USD / IDR", "EUR / USD", "USD / JPY", "USD / CNY"} <= fx_names


def test_smart_alerts_trigger_on_large_market_move_and_policy_headline():
    news = [{"title": "Bank Indonesia announces BI Rate decision", "summary": "", "url": "https://example.com"}]
    macro = {"indices": [{"name": "IHSG", "symbol": "^JKSE", "change_pct": -2.1, "value": 7000, "date": "2026-11-30", "source": "Yahoo Finance"}]}
    alerts = build_smart_alerts(news, macro, 1.5)
    assert any(item["kind"] == "MARKET MOVE" for item in alerts)
    assert any(item["kind"] == "MACRO NEWS" for item in alerts)
    assert "SMART MACRO ALERT" in build_smart_alert_message(alerts)

def test_telegram_401_error_does_not_expose_bot_token(monkeypatch):
    import macro_global_intelligence as module

    token = "dummy-secret-token"
    class UnauthorizedResponse:
        status_code = 401

    def fake_post(*args, **kwargs):
        return UnauthorizedResponse()

    monkeypatch.setattr(module.requests, "post", fake_post)
    secrets = {
        "telegram": {
            "bot_token": token,
            "allowed_chat_ids": ["123456"],
        }
    }
    try:
        module.send_telegram_message("test", secrets)
    except RuntimeError as exc:
        message = str(exc)
        assert "401 Unauthorized" in message
        assert token not in message
        assert "BotFather" in message
    else:
        raise AssertionError("HTTP 401 must be reported as a safe configuration error")
