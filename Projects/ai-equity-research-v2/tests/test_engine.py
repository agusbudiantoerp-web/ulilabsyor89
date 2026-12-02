import unittest
from io import BytesIO
import pandas as pd
from engine import normalize_ticker, calculate_dcf, dcf_sensitivity, _statement_value, is_financial_institution, _safe_info, _safe_fast_info, _resolve_net_borrowing, _prepare_price_history, _company_officers, _disclosed_major_shareholders
from reports import make_excel_report, make_pdf_report
from security import parse_allowed_chat_ids, is_authorized_chat

class EngineTests(unittest.TestCase):
    def test_prepare_price_history_adds_string_date_before_use(self):
        source = pd.DataFrame(
            {"Close": [10.0, 11.0], "Open": [9.0, 10.0]},
            index=pd.to_datetime(["2026-11-30", "2026-12-01"]),
        )
        history = _prepare_price_history(source)
        self.assertEqual(history["Date"].iloc[-1], "2026-12-01")
        self.assertEqual(history["Close"].iloc[-1], 11.0)

    def test_company_officers_uses_only_provider_supplied_roles(self):
        result = _company_officers({
            "companyOfficers": [
                {"name": "Example Person", "title": "President Director", "age": 50},
                {"name": "Another Person", "title": "Commissioner"},
            ]
        })
        self.assertEqual(len(result), 2)
        self.assertIn("Yahoo Finance companyOfficers", result["Provider"].iloc[0])

    def test_disclosed_shareholders_filters_above_one_percent(self):
        institutional = pd.DataFrame([
            {"Holder": "Holder A", "% Out": 0.025, "Shares": 1000},
            {"Holder": "Holder B", "% Out": 0.005, "Shares": 200},
        ])
        funds = pd.DataFrame([
            {"Holder": "Fund C", "% Out": 1.5, "Shares": 500},
        ])
        result = _disclosed_major_shareholders(institutional, funds)
        self.assertEqual(set(result["Shareholder"]), {"Holder A", "Fund C"})
        self.assertAlmostEqual(
            float(result.loc[result["Shareholder"] == "Holder A", "Ownership (%)"].iloc[0]),
            2.5,
        )

    def test_net_borrowing_uses_issuance_less_repayments(self):
        frame = pd.DataFrame(
            [[100.0], [-30.0], [20.0]],
            index=["Long Term Debt Issuance", "Long Term Debt Payments", "Short Term Debt Issuance"],
            columns=[pd.Timestamp("2025-12-31")],
        )
        value, source = _resolve_net_borrowing(frame)
        self.assertEqual(value, 90.0)
        self.assertIn("debt issuance less debt repayments", source)

    def test_net_borrowing_prefers_direct_net_debt_row(self):
        frame = pd.DataFrame(
            [[45.0], [100.0], [-30.0]],
            index=["Net Debt Issuance", "Long Term Debt Issuance", "Long Term Debt Payments"],
            columns=[pd.Timestamp("2025-12-31")],
        )
        value, source = _resolve_net_borrowing(frame)
        self.assertEqual(value, 45.0)
        self.assertIn("net debt issuance", source.lower())

    def test_net_borrowing_is_not_inferred_from_incomplete_rows(self):
        frame = pd.DataFrame(
            [[100.0]],
            index=["Long Term Debt Issuance"],
            columns=[pd.Timestamp("2025-12-31")],
        )
        value, source = _resolve_net_borrowing(frame)
        self.assertIsNone(value)
        self.assertEqual(source, "unavailable; debt issuance and repayment rows are incomplete")
    def test_safe_info_returns_metadata(self):
        class FakeTicker:
            def get_info(self):
                return {"currency": "IDR", "sharesOutstanding": 1000}
        self.assertEqual(_safe_info(FakeTicker(), attempts=1)["currency"], "IDR")

    def test_safe_fast_info_reads_required_fields(self):
        class FakeTicker:
            fast_info = {
                "currency": "IDR",
                "shares": 1000,
                "market_cap": 2500000,
                "last_price": 2500,
            }
        result = _safe_fast_info(FakeTicker(), attempts=1)
        self.assertEqual(result["shares"], 1000)
        self.assertEqual(result["market_cap"], 2500000)

    def test_safe_metadata_failure_degrades_to_empty_dict(self):
        class FakeTicker:
            def get_info(self):
                raise RuntimeError("temporary Yahoo metadata failure")
            @property
            def info(self):
                raise RuntimeError("temporary Yahoo metadata failure")
            @property
            def fast_info(self):
                raise RuntimeError("temporary Yahoo metadata failure")
        self.assertEqual(_safe_info(FakeTicker(), attempts=1), {})
        self.assertEqual(_safe_fast_info(FakeTicker(), attempts=1), {})
    def test_idx_ticker_suffix(self): self.assertEqual(normalize_ticker("antm"), "ANTM.JK")
    def test_explicit_suffix_kept(self): self.assertEqual(normalize_ticker("ANTM.JK"), "ANTM.JK")
    def test_non_idx_exchange_rejected_in_v1(self):
        with self.assertRaises(ValueError): normalize_ticker("AAPL.US")
    def test_empty_ticker_rejected(self):
        with self.assertRaises(ValueError): normalize_ticker("")
    def test_dcf_unavailable_without_fcf(self): self.assertFalse(calculate_dcf({"ratios":{"Free cash flow":None}})["available"])
    def test_dcf_rejects_invalid_discount_spread(self): self.assertFalse(calculate_dcf({"ratios":{"Free cash flow":100}},wacc=.02,terminal_growth=.03)["available"])
    def test_dcf_rejects_invalid_years(self): self.assertFalse(calculate_dcf({"ratios":{"Free cash flow":100}},years=0)["available"])
    def test_dcf_calculates_positive_fcf_as_equity_cash_flow_proxy(self):
        result=calculate_dcf({"ratios":{"Free cash flow":100,"Total debt":20,"Cash and equivalents":30,"Shares outstanding":10}})
        self.assertTrue(result["available"])
        self.assertEqual(result["cash_flow_method"], "FCFE_PROXY")
        self.assertIsNone(result["enterprise_value"])
        self.assertGreater(result["equity_value"], 0)
        self.assertIsInstance(result["forecast"], pd.DataFrame)
    def test_dcf_fcff_uses_wacc_and_subtracts_net_debt(self):
        data = {"financial_currency": "IDR", "currency": "IDR", "ratios": {
            "FCFF": 120.0, "Total debt": 50.0, "Cash and equivalents": 20.0,
            "Shares outstanding": 10.0,
        }}
        result = calculate_dcf(data, cash_flow_method="FCFF", wacc=0.12, terminal_growth=0.02)
        self.assertTrue(result["available"])
        self.assertEqual(result["cash_flow_method"], "FCFF")
        self.assertAlmostEqual(result["net_debt"], 30.0)
        self.assertAlmostEqual(result["equity_value"], result["enterprise_value"] - 30.0)

    def test_dcf_fcfe_does_not_subtract_net_debt_twice(self):
        data = {"financial_currency": "IDR", "currency": "IDR", "ratios": {
            "FCFE": 100.0, "Total debt": 50.0, "Cash and equivalents": 20.0,
            "Shares outstanding": 10.0,
        }}
        result = calculate_dcf(data, cash_flow_method="FCFE", cost_of_equity=0.11, terminal_growth=0.02)
        self.assertTrue(result["available"])
        self.assertEqual(result["cash_flow_method"], "FCFE")
        self.assertIsNone(result["enterprise_value"])
        self.assertIsNone(result["net_debt"])
        self.assertEqual(result["discount_rate"], 0.11)
        self.assertAlmostEqual(result["equity_value"], result["pv_forecast"] + result["pv_terminal_value"])

    def test_dcf_auto_labels_yahoo_free_cash_flow_as_fcfe_proxy(self):
        data = {"financial_currency": "IDR", "currency": "IDR", "ratios": {
            "Free cash flow": 100.0, "Total debt": 50.0, "Cash and equivalents": 20.0,
            "Shares outstanding": 10.0,
        }}
        result = calculate_dcf(data, cost_of_equity=0.11, terminal_growth=0.02)
        self.assertTrue(result["available"])
        self.assertEqual(result["cash_flow_method"], "FCFE_PROXY")
        self.assertIsNone(result["enterprise_value"])
        self.assertTrue(any("FCFE proxy" in warning for warning in result["model_warnings"]))

    def test_dcf_auto_falls_back_to_positive_fcfe_when_fcff_is_not_positive(self):
        data = {"financial_currency": "IDR", "currency": "IDR", "ratios": {
            "FCFF": -10.0, "FCFE": 80.0, "Shares outstanding": 10.0,
        }}
        result = calculate_dcf(data, cost_of_equity=0.11, terminal_growth=0.02)
        self.assertTrue(result["available"])
        self.assertEqual(result["cash_flow_method"], "FCFE")

    def test_fcff_requires_debt_cash_bridge(self):
        result = calculate_dcf(
            {"ratios": {"FCFF": 100, "Shares outstanding": 10}},
            cash_flow_method="FCFF",
        )
        self.assertFalse(result["available"])
        self.assertIn("debt and cash", result["reason"].lower())

    def test_fcfe_proxy_reports_export(self):
        data = sample_data()
        data["ratios"].update({
            "Total debt": 20, "Cash and equivalents": 30,
            "Shares outstanding": 10,
        })
        dcf = calculate_dcf(data, cost_of_equity=0.11, terminal_growth=0.02)
        self.assertTrue(dcf["available"])
        self.assertEqual(dcf["cash_flow_method"], "FCFE_PROXY")
        research_context = {
            "Technical Indicators": {"RSI14": 54.0},
            "Comparable Valuation": pd.DataFrame([{"Ticker": "ANTM.JK", "P/E": 12.0}]),
        }
        thesis = {"title": "ANTM Investment Thesis", "base_case": "Test only"}
        self.assertTrue(make_pdf_report(data, dcf, research_thesis=thesis, research_context=research_context).startswith(b"%PDF"))
        workbook = pd.ExcelFile(BytesIO(make_excel_report(data, dcf, research_thesis=thesis, research_context=research_context)))
        self.assertIn("DCF Valuation", workbook.sheet_names)
        self.assertIn("Technical Indicators", workbook.sheet_names)
        self.assertIn("Comparable Valuation", workbook.sheet_names)
        self.assertIn("Investment Thesis", workbook.sheet_names)

    def test_dcf_rejects_negative_fcf(self):
        result=calculate_dcf({"ratios":{"Free cash flow":-100}})
        self.assertFalse(result["available"])
    def test_dcf_sensitivity_returns_matrix(self):
        result=dcf_sensitivity({"currency":"IDR","ratios":{"Free cash flow":100,"Total debt":20,"Cash and equivalents":30,"Shares outstanding":10}})
        self.assertTrue(result["available"])
        self.assertEqual(result["matrix"].shape, (3, 4))
    def test_dcf_sensitivity_rejects_wacc_below_terminal_growth(self):
        result=dcf_sensitivity({"ratios":{"Free cash flow":100}}, wacc_rates=[0.02], terminal_growth=0.03)
        self.assertFalse(result["available"])
    def test_dcf_disabled_for_bank_ticker(self):
        result=calculate_dcf({"ticker":"BBCA.JK","company":"PT Bank Central Asia Tbk","sector":"Financial Services","ratios":{"Free cash flow":100}})
        self.assertFalse(result["available"]); self.assertIn("bank",result["reason"].lower())
    def test_financial_institution_detection(self):
        self.assertTrue(is_financial_institution({"industry":"Banks - Regional"}))
        self.assertFalse(is_financial_institution({"sector":"Basic Materials","industry":"Gold"}))
    def test_statement_uses_latest_period(self):
        frame=pd.DataFrame([[200,100]],index=["Total Revenue"],columns=[pd.Timestamp("2024-12-31"),pd.Timestamp("2025-12-31")])
        self.assertEqual(_statement_value(frame,["Total Revenue"]),100)
    def test_statement_newest_column_first(self):
        frame=pd.DataFrame([[100,200]],index=["Total Revenue"],columns=[pd.Timestamp("2025-12-31"),pd.Timestamp("2024-12-31")])
        self.assertEqual(_statement_value(frame,["Total Revenue"]),100)
    def test_excel_report(self):
        book=pd.ExcelFile(BytesIO(make_excel_report(sample_data())))
        self.assertIn("Summary",book.sheet_names); self.assertIn("Fundamentals",book.sheet_names); self.assertIn("Price History",book.sheet_names)
    def test_pdf_report(self): self.assertTrue(make_pdf_report(sample_data()).startswith(b"%PDF"))
    def test_allowlist_parses_multiple_ids(self): self.assertEqual(parse_allowed_chat_ids("123, -456"),{123,-456})
    def test_allowlist_rejects_invalid_id(self):
        with self.assertRaises(ValueError): parse_allowed_chat_ids("123,abc")
    def test_empty_allowlist_denies_all(self): self.assertFalse(is_authorized_chat(123,set()))
    def test_only_matching_chat_allowed(self):
        self.assertTrue(is_authorized_chat(123,{123})); self.assertFalse(is_authorized_chat(456,{123})); self.assertFalse(is_authorized_chat(None,{123}))

def sample_data():
    return {"ticker":"ANTM.JK","company":"PT Aneka Tambang & Co.","sector":"Basic Materials","industry":"Metals","currency":"IDR","as_of":"2026-11-05T00:00:00+00:00","price":1500.0,"change_pct":1.2,"period_return_pct":12.0,"trend":"Bullish","rsi14":55.0,"annualized_volatility_pct":30.0,"data_source":"Yahoo Finance via yfinance","disclaimer":"Data may be delayed.","ratios":{"Revenue":1000,"Free cash flow":100},"history":pd.DataFrame([{"Date":"2026-11-04","Open":1490,"High":1510,"Low":1480,"Close":1500,"Volume":100000}])}

if __name__ == "__main__": unittest.main()
