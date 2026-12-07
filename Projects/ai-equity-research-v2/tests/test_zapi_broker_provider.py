import pytest
from zapi_broker_provider import fetch_broker_intelligence

def test_missing_key_fails_without_network(monkeypatch):
    monkeypatch.delenv("ZAPI_KEY",raising=False)
    with pytest.raises(RuntimeError,match="ZAPI_KEY is not configured"):
        fetch_broker_intelligence("BBCA",api_key="")

def test_ticker_validation():
    with pytest.raises(ValueError):
        fetch_broker_intelligence("BBCA.JK",api_key="test")
