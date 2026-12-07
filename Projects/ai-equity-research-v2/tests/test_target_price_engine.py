import pytest
from target_price_engine import build_target_price, ev_ebitda_target_price, pbv_target_price, per_target_price

def test_per_target_price():
    assert per_target_price(100, 12) == 1200

def test_pbv_target_price():
    assert pbv_target_price(500, 2.0) == 1000

def test_ev_ebitda_target_price_handles_net_cash_and_fx():
    assert ev_ebitda_target_price(1000, 8, -2000, 100, 15000) == 1500000

def test_weighted_target_price_is_not_a_single_dcf_value():
    result = build_target_price([
        {"name": "DCF", "method": "FCFF", "value": 800, "weight": 1},
        {"name": "P/E", "method": "Forward P/E", "value": 1200, "weight": 3},
    ], current_price=1000, horizon_months=12)
    assert result["available"] is True
    assert result["target_price"] == pytest.approx(1100)
    assert result["upside_downside_pct"] == pytest.approx(10)
    assert result["classification"] == "VALUATION_DERIVED_TARGET_PRICE"
    assert result["method_count"] == 2

def test_missing_methods_are_excluded_not_fabricated():
    result = build_target_price([{"name": "P/BV", "method": "P/BV", "available": False, "reason": "BVPS missing"}], current_price=1000)
    assert result["available"] is False
    assert "At least two independent valuation methods" in result["reason"]

@pytest.mark.parametrize("kwargs", [{"forward_eps": 0, "target_pe": 10}, {"forward_eps": 10, "target_pe": -1}])
def test_per_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        per_target_price(**kwargs)

def test_ev_ebitda_rejects_non_positive_equity_value():
    with pytest.raises(ValueError):
        ev_ebitda_target_price(100, 5, 1000, 1)

def test_target_price_rejects_bad_weights_and_horizon():
    with pytest.raises(ValueError):
        build_target_price([{"name": "DCF", "method": "DCF", "value": 100, "weight": 0}], 90)
    with pytest.raises(ValueError):
        build_target_price([{"name": "DCF", "method": "DCF", "value": 100, "weight": 1}], 90, 0)

def test_single_dcf_is_not_mislabeled_as_target_price():
    result = build_target_price(
        [{"name": "DCF", "method": "FCFF", "value": 860, "weight": 1}],
        current_price=1000,
    )
    assert result["available"] is False
    assert "single DCF result must remain labelled DCF Intrinsic Value" in result["reason"]
