import pytest
from zapi_broker_provider import fetch_broker_intelligence

def test_missing_key_fails_without_network(monkeypatch):
    monkeypatch.delenv("ZAPI_KEY",raising=False)
    with pytest.raises(RuntimeError,match="ZAPI_KEY is not configured"):
        fetch_broker_intelligence("BBCA",api_key="")

def test_ticker_validation():
    with pytest.raises(ValueError):
        fetch_broker_intelligence("BBCA.JK",api_key="test")


def test_provider_normalizes_live_broker_orderbook_and_trade_data(monkeypatch):
    import zapi_broker_provider as provider
    def fake_get(endpoint, params, *, api_key, timeout=20):
        if endpoint.endswith("broker-summary"):
            return {"buyers":[{"broker":"YP","lots":120}],"sellers":[{"broker":"PD","lots":50}]},b"broker"
        if endpoint.endswith("orderbook"):
            return {"bids":[{"price":100,"lots":20}],"asks":[{"price":101,"lots":10}]},b"book"
        return {"items":[{"time":"10:00:00","price":100,"lots":5,"action":"BUY","sequence":1}]},b"trades"
    monkeypatch.setattr(provider,"_get",fake_get)
    result=provider.fetch_broker_intelligence("BBCA",api_key="not-logged")
    assert result["data_class"]=="LIVE_API"
    assert result["broker_summary"][0]["net_lots"]==120
    assert result["broker_summary"][1]["net_lots"]==-50
    assert result["orderbook"]["imbalance"]==pytest.approx(1/3)
    assert result["running_trades"][0]["action"]=="BUY"
