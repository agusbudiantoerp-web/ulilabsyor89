import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macro_global_intelligence import classify_news, build_research_report, telegram_settings

def test_classify_news_maps_rates_to_banks():
    item = classify_news({"title": "Bank Indonesia mempertahankan suku bunga", "summary": "", "url": "https://example.com"})
    assert "Perbankan & Keuangan" in item["sectors"]
    assert "BBCA.JK" in item["tickers"]

def test_report_includes_sources_and_caveats():
    report = build_research_report([{"title": "Global inflation update", "url": "https://example.com", "source": "Example"}], {"market": []})
    assert "https://example.com" in report
    assert "not a verified causal" in report

def test_telegram_requires_allowlist():
    token, allowed = telegram_settings({"telegram": {"bot_token": "dummy", "allowed_chat_ids": []}})
    assert token == "dummy" and not allowed

def test_telegram_secret_allowlist_parses():
    token, allowed = telegram_settings({"telegram": {"bot_token": "dummy", "allowed_chat_ids": [-100123, 456]}})
    assert token == "dummy" and allowed == {"-100123", "456"}
