import pytest
from broker_flow_adapter import normalize_flow_csv

def test_broker_flow_normalization_has_provenance():
    result=normalize_flow_csv(b"Date,Ticker,Broker,Buy Value,Sell Value\n2026-12-01,BBCA,YP,1000,700\n",source_name="Broker CSV",data_class="MANUAL_CSV")
    row=result["records"].iloc[0]
    assert row.net_value==300
    assert row.data_class=="MANUAL_CSV"
    assert result["research_eligible"] is True
    assert result["live_eligible"] is False

def test_simulated_data_is_explicitly_not_live_eligible():
    result=normalize_flow_csv(b"Date,Ticker,Foreign Buy,Foreign Sell\n2026-12-01,BBCA,1000,500\n",source_name="sample",data_class="SIMULATED",flow_type="FOREIGN")
    assert result["records"].iloc[0].net_value==500
    assert result["research_eligible"] is False
    assert result["live_eligible"] is False

def test_invalid_rows_rejected():
    with pytest.raises(ValueError):
        normalize_flow_csv(b"Date,Ticker,Broker,Buy Value,Sell Value\nbad,BBCA,YP,100,10\n",source_name="x",data_class="MANUAL_CSV")
