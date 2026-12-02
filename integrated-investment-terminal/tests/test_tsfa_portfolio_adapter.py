import unittest
from types import SimpleNamespace

from adapters.tsfa_portfolio import tsfa_positions_to_contracts


HASH = "b" * 64


class FakeFrame:
    def __init__(self, records):
        self.records = records

    def to_dict(self, orient):
        if orient != "records":
            raise ValueError("unexpected orient")
        return self.records


class TSFAPortfolioAdapterTests(unittest.TestCase):
    def setUp(self):
        self.result = SimpleNamespace(positions=FakeFrame([
            {
                "Market": "Indonesia",
                "Ticker": "BBCA",
                "Quantity_Shares": 100,
                "Average_Cost": 9500,
                "Currency": "IDR",
            }
        ]))
        self.kwargs = {
            "owner_id": "issuer|subject",
            "portfolio_id": "main",
            "as_of": "2026-12-02T08:00:00+07:00",
            "source_fingerprint": HASH,
        }

    def test_maps_indonesia_idr_holding(self):
        positions = tsfa_positions_to_contracts(self.result, **self.kwargs)
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0].market, "IDX")
        self.assertEqual(positions[0].instrument_id, "BBCA")
        self.assertEqual(positions[0].quantity, "100")
        self.assertEqual(positions[0].currency, "IDR")

    def test_rejects_unknown_market_or_currency(self):
        bad = SimpleNamespace(positions=FakeFrame([
            {"Market": "United States", "Ticker": "AAPL",
             "Quantity_Shares": 1, "Average_Cost": 100, "Currency": "USD"}
        ]))
        with self.assertRaises(ValueError):
            tsfa_positions_to_contracts(bad, **self.kwargs)

    def test_rejects_missing_or_empty_positions(self):
        with self.assertRaises(ValueError):
            tsfa_positions_to_contracts(SimpleNamespace(), **self.kwargs)
        with self.assertRaises(ValueError):
            tsfa_positions_to_contracts(
                SimpleNamespace(positions=FakeFrame([])), **self.kwargs
            )


if __name__ == "__main__":
    unittest.main()
