"""Regression tests for Quant Terminal's Zapi integration (stdlib unittest)."""
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import server
import zapi
import market_universe


class ZapiFreshnessTests(unittest.TestCase):
    def test_simulated_history_ends_at_current_wib_trading_day(self):
        dates, prices, volumes, groups, source = server.sim_prices()
        today = datetime.now(zapi.WIB).date()
        self.assertLessEqual(dates[-1], today)
        self.assertGreaterEqual((today - dates[-1]).days, 0)
        self.assertLessEqual((today - dates[-1]).days, 3)
        self.assertEqual(source, "simulasi")

    def test_index_html_has_server_token_injection_placeholder(self):
        index_path = os.path.join(ROOT, "index.html")
        with open(index_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("window.QT_TOKEN='__QT_TOKEN__'", html)

    def _csv(self, path, rows=120, last_date="2026-12-02"):
        with open(path, "w", encoding="utf-8") as f:
            f.write("Date,Close,Volume\n")
            for i in range(rows):
                f.write(f"{last_date},100,1000\n")

    def test_recent_complete_history_is_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            self._csv(fp)
            with patch.object(zapi, "wib_today", return_value=date(2026, 12, 2)):
                self.assertTrue(zapi._fresh(fp))

    def test_old_trading_date_is_not_fresh_even_if_file_was_touched(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            self._csv(fp, last_date="2026-11-20")
            with patch.object(zapi, "wib_today", return_value=date(2026, 12, 2)):
                self.assertFalse(zapi._fresh(fp))

    def test_future_trading_date_is_not_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            self._csv(fp, last_date="2026-12-10")
            with patch.object(zapi, "wib_today", return_value=date(2026, 12, 2)):
                self.assertFalse(zapi._fresh(fp))

    def test_short_history_is_not_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            self._csv(fp, rows=20)
            with patch.object(zapi, "wib_today", return_value=date(2026, 12, 2)):
                self.assertFalse(zapi._fresh(fp))


class BacktestStatisticsTests(unittest.TestCase):
    def test_cagr_uses_number_of_return_periods_not_equity_points(self):
        result = server.stats([100.0, 110.0, 121.0], [])
        self.assertAlmostEqual(result["ret"], 0.21)
        expected = 1.1 ** 252 - 1
        self.assertLess(abs(result["cagr"] - expected) / expected, 1e-12)

    def test_flat_equity_does_not_report_infinite_sharpe_or_sortino(self):
        result = server.stats([100.0, 100.0, 100.0], [])
        self.assertIsNone(result["sharpe"])
        self.assertIsNone(result["sortino"])

    def test_invalid_or_too_short_equity_returns_unavailable_metrics(self):
        for equity in ([100.0], [0.0, 100.0], [100.0, float("nan")]):
            result = server.stats(equity, [])
            self.assertIsNone(result["ret"])
            self.assertIsNone(result["cagr"])
            self.assertIsNone(result["mdd"])


class PortfolioTimingTests(unittest.TestCase):
    def test_portfolio_uses_previous_bar_signal_and_rank(self):
        dates = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]
        px = {"A": [100.0, 100.0, 110.0], "B": [100.0, 100.0, 110.0]}
        sig = {"A": [0, 1, 0], "B": [0, 1, 0]}
        rank_indices = []
        def rank(symbol, index):
            rank_indices.append(index)
            return 1.0 if symbol == "A" else 0.0
        with patch.object(server, "DATES", dates):
            equity, trades, positions, *_ = server.run_port(
                ["A", "B"], sig, 1, rank, 0, 1000.0, 0.0, False,
                i0=0, i1=3, px=px
            )
        self.assertEqual(rank_indices, [1, 1])
        self.assertEqual(len(trades), 1)
        self.assertAlmostEqual(trades[0]["pnl"], 0.0)
        self.assertEqual(len(equity), 3)


class BacktestExecutionCostTests(unittest.TestCase):
    def test_fee_and_board_lot_are_applied_to_entry_and_exit(self):
        equity, trades, *_ = server.backtest(
            [100.0, 100.0, 110.0], [1, 1, 1], 0, 20000.0,
            fee=0.01, lot=100
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["qty"] % 100, 0)
        self.assertEqual(trades[0]["qty"], 100)
        self.assertAlmostEqual(trades[0]["pnl"], 790.0)

    def test_close_only_stop_loss_fills_at_observed_close_after_gap(self):
        _, trades, *_ = server.backtest(
            [100.0, 100.0, 90.0], [1, 1, 1], 5, 10000.0
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["p1"], 90.0)
        self.assertAlmostEqual(trades[0]["pnl"], -1000.0)


class WalkForwardScoreTests(unittest.TestCase):
    def test_unavailable_sharpe_ranks_below_finite_scores(self):
        self.assertEqual(server._sharpe_score(None), float("-inf"))
        self.assertEqual(server._sharpe_score(float("nan")), float("-inf"))
        self.assertEqual(server._sharpe_score(1.25), 1.25)


class OptimizationNullSharpeTests(unittest.TestCase):
    def test_universe_handles_all_flat_assets_without_sharpe(self):
        dates = [date(2025, 1, 1) + __import__("datetime").timedelta(days=i) for i in range(301)]
        prices = {"A": [100.0] * 301, "B": [200.0] * 301}
        with patch.object(server, "DATES", dates), patch.object(server, "PRICES", prices), patch.object(server, "GROUPS", {"Global": ["A", "B"]}), patch.object(server, "VOL", {}):
            result = server.universe({"asset": ["A"], "strat": ["sma"], "fast": ["20"], "slow": ["60"], "rules": ["0"]})
        self.assertNotIn("error", result)
        self.assertIsNone(result["med"])
        self.assertTrue(all(row["sharpe"] is None for row in result["rows"]))

    def test_portfolio_walkforward_handles_all_flat_training_folds(self):
        dates = [date(2026, 1, 1) + __import__("datetime").timedelta(days=i) for i in range(100)]
        prices = {"A": [100.0] * 100, "B": [200.0] * 100}
        with patch.object(server, "DATES", dates), patch.object(server, "PRICES", prices), patch.object(server, "GROUPS", {"Global": ["A", "B"]}), patch.object(server, "VOL", {}):
            result = server.pwf({"asset": ["A"], "strat": ["sma"], "train": ["60"], "test": ["10"], "rules": ["0"]})
        self.assertNotIn("error", result)
        self.assertIsNone(result["mean_is"])
        self.assertIsNone(result["eff"])
        self.assertIsNone(result["full"]["sh"])

    def test_multi_asset_walkforward_handles_all_flat_assets(self):
        dates = [date(2026, 1, 1) + __import__("datetime").timedelta(days=i) for i in range(100)]
        prices = {"A": [100.0] * 100, "B": [200.0] * 100}
        with patch.object(server, "DATES", dates), patch.object(server, "PRICES", prices), patch.object(server, "GROUPS", {"Global": ["A", "B"]}), patch.object(server, "VOL", {}):
            result = server.mwf({"strat": ["sma"], "train": ["60"], "test": ["10"], "rules": ["0"]})
        self.assertNotIn("error", result)
        self.assertIsNone(result["medOOS"])
        self.assertIsNone(result["medIS"])

    def test_walkforward_handles_all_flat_training_folds(self):
        dates = [date(2026, 1, 1) + __import__("datetime").timedelta(days=i) for i in range(100)]
        prices = {"A": [100.0] * 100}
        with patch.object(server, "DATES", dates), patch.object(server, "PRICES", prices), patch.object(server, "GROUPS", {"Global": ["A"]}), patch.object(server, "VOL", {}):
            result = server.walkforward({"asset": ["A"], "strat": ["sma"], "train": ["60"], "test": ["10"], "rules": ["0"]})
        self.assertNotIn("error", result)
        self.assertIsNone(result["mean_is"])
        self.assertIsNone(result["eff"])
        self.assertIsNone(result["full"]["sh"])


class IDXAutoRejectionTests(unittest.TestCase):
    def test_ara_uses_price_tiers(self):
        self.assertTrue(server.idx_limit_hit(100.0, 135.0, True))
        self.assertTrue(server.idx_limit_hit(1000.0, 1250.0, True))
        self.assertTrue(server.idx_limit_hit(6000.0, 7200.0, True))
        self.assertFalse(server.idx_limit_hit(1000.0, 1070.0, True))

    def test_arb_is_asymmetric_seven_percent_above_fourteen_rupiah(self):
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False))
        self.assertFalse(server.idx_limit_hit(1000.0, 850.0, True))
        self.assertFalse(server.idx_limit_hit(1000.0, 950.0, False))

    def test_backtest_and_portfolio_share_the_same_arb_rule(self):
        prices = [1000.0, 930.0]
        with patch.object(server, "DATES", [date(2026, 12, 2), date(2026, 12, 3)]):
            self.assertTrue(server.ar_hit(prices, 1, False))
            self.assertFalse(server.ar_hit(prices, 1, True))


    def test_low_price_stocks_use_one_rupiah_limit(self):
        self.assertTrue(server.idx_limit_hit(10.0, 11.0, True))
        self.assertTrue(server.idx_limit_hit(10.0, 9.0, False))
        self.assertTrue(server.idx_limit_hit(14.0, 13.0, False))
        self.assertFalse(server.idx_limit_hit(14.0, 13.5, False))
        self.assertFalse(server.idx_limit_hit(15.0, 14.0, False, date(2026, 12, 3)))


    def test_low_price_rule_starts_28_september_2026(self):
        self.assertFalse(server.idx_limit_hit(10.0, 9.0, False, date(2026, 9, 27)))
        self.assertTrue(server.idx_limit_hit(10.0, 9.0, False, date(2026, 9, 28)))
        self.assertTrue(server.idx_limit_hit(10.0, 11.0, True, date(2026, 9, 28)))
        self.assertFalse(server.idx_limit_hit(11.0, 10.0, False, date(2026, 9, 28)))

    def test_historical_arb_regimes_use_trade_date(self):
        # Standard-board timeline: 7% -> 15% -> symmetric -> 15% -> 7%.
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False, date(2022, 5, 2)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2022, 5, 2)))
        self.assertFalse(server.idx_limit_hit(1000.0, 950.0, False, date(2022, 5, 2)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2023, 7, 3)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2023, 9, 3)))
        self.assertFalse(server.idx_limit_hit(1000.0, 850.0, False, date(2023, 9, 4)))
        self.assertTrue(server.idx_limit_hit(1000.0, 650.0, False, date(2023, 9, 4)))
        self.assertFalse(server.idx_limit_hit(1000.0, 860.0, False, date(2025, 5, 2)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2025, 5, 2)))
        self.assertTrue(server.idx_limit_hit(1000.0, 650.0, False, date(2025, 5, 2)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2026, 9, 27)))
        self.assertTrue(server.idx_limit_hit(1000.0, 850.0, False, date(2026, 9, 28)))
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False, date(2026, 10, 19)))
        self.assertFalse(server.idx_limit_hit(1000.0, 950.0, False, date(2026, 10, 19)))
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False, date(2026, 10, 20)))
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False, date(2026, 12, 31)))
        self.assertFalse(server.idx_limit_hit(1000.0, 850.0, False, date(2027, 1, 1)))
        self.assertTrue(server.idx_limit_hit(1000.0, 650.0, False, date(2027, 1, 1)))
        self.assertTrue(server.idx_limit_hit(1000.0, 750.0, False, date(2027, 1, 1)))
        self.assertTrue(server.idx_limit_hit(10.0, 9.0, False, date(2027, 1, 1)))
        self.assertFalse(server.idx_limit_hit(11.0, 10.2, False, date(2026, 10, 19)))
        self.assertFalse(server.idx_limit_hit(11.0, 10.2, False, date(2026, 10, 20)))
        self.assertTrue(server.idx_limit_hit(11.0, 10.0, False, date(2026, 10, 20)))
        self.assertTrue(server.idx_limit_hit(11.0, 10.0, False, date(2026, 12, 31)))

    def test_backtest_slice_uses_global_trade_date_offset(self):
        cases = [
            (date(2022, 5, 2), 1, 0),   # 10% decline exceeds the then 7% ARB
            (date(2023, 7, 3), 0, 1),   # 10% decline is below the temporary 15% ARB
        ]
        for trade_day, expected_delayed, expected_trades in cases:
            with patch.object(server, "DATES", [trade_day - __import__("datetime").timedelta(days=2), trade_day - __import__("datetime").timedelta(days=1), trade_day]):
                _, trades, _, delayed = server.backtest(
                    [1000.0, 1000.0, 900.0], [1, 0, 0], 0, 100000.0,
                    fee=0.0, lot=100, ticks=False, limits=True, date_offset=0
                )
            self.assertEqual(delayed, expected_delayed)
            self.assertEqual(len(trades), expected_trades)


    def test_historical_rules_do_not_guess_before_supported_period_or_low_price_board(self):
        self.assertFalse(server.idx_limit_hit(1000.0, 900.0, False, date(2020, 3, 9)))
        self.assertFalse(server.idx_limit_hit(1000.0, 900.0, False, date(2020, 3, 10)))
        self.assertFalse(server.idx_limit_hit(1000.0, 850.0, False, date(2020, 3, 10)))
        self.assertTrue(server.idx_limit_hit(1000.0, 930.0, False, date(2020, 3, 13)))
        self.assertFalse(server.idx_limit_hit(1000.0, 900.0, False, date(2019, 12, 2)))
        self.assertFalse(server.idx_limit_hit(20.0, 18.0, False, date(2025, 5, 2)))
        self.assertFalse(server.idx_limit_hit(1000.0, 900.0, False, date(2027, 1, 1)))


class FinalDayArbExecutionTests(unittest.TestCase):
    def test_single_asset_backtest_does_not_force_sell_at_final_arb_close(self):
        with patch.object(server, "DATES", [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]):
            equity, trades, _, delayed = server.backtest(
                [1000.0, 1000.0, 930.0], [1, 0, 0], 0, 100000.0,
                fee=0.0, lot=100, ticks=False, limits=True
            )
        self.assertEqual(trades, [])
        self.assertEqual(delayed, 1)
        self.assertAlmostEqual(equity[-1], 93000.0)

    def test_portfolio_does_not_force_sell_at_final_arb_close(self):
        dates = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
        prices = {"A": [1000.0, 1000.0, 930.0]}
        signals = {"A": [1, 0, 0]}
        with patch.object(server, "DATES", dates):
            equity, trades, positions, delayed, *_ = server.run_port(
                ["A"], signals, 1, lambda symbol, index: 1.0,
                0, 100000.0, 0.0, True, i0=0, i1=3, px=prices
            )
        self.assertEqual(trades, [])
        self.assertEqual(delayed, 1)
        self.assertAlmostEqual(equity[-1], 93000.0)


class BacktestTimingTests(unittest.TestCase):
    def test_backtest_uses_previous_bar_signal_not_same_bar_signal(self):
        prices = [100.0, 100.0, 110.0, 110.0]
        signals = [1, 0, 0, 0]
        equity, trades, exposure, delayed = server.backtest(
            prices, signals, 0, 10000.0
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["i0"], 1)
        self.assertEqual(trades[0]["i1"], 2)
        self.assertAlmostEqual(trades[0]["p0"], 100.0)
        self.assertAlmostEqual(trades[0]["p1"], 110.0)
        self.assertGreater(equity[-1], 10000.0)

    def test_backtest_executes_signal_one_bar_after_it_is_observed(self):
        equity, trades, exposure, delayed = server.backtest(
            [100.0, 101.0, 102.0], [0, 1, 1], 0, 10000.0
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["i0"], 2)
        self.assertEqual(trades[0]["p0"], 102.0)


class CorrelationValidationTests(unittest.TestCase):
    def test_correlation_returns_none_for_constant_series(self):
        self.assertIsNone(server._correlation([1.0, 1.0, 1.0], [2.0, 3.0, 4.0]))
        self.assertIsNone(server._correlation([1.0, 2.0], [5.0, 5.0]))

    def test_correlation_returns_none_for_mismatched_or_short_series(self):
        self.assertIsNone(server._correlation([1.0, 2.0], [1.0]))
        self.assertIsNone(server._correlation([1.0], [1.0]))

    def test_correlation_is_bounded_and_handles_perfect_relationships(self):
        self.assertAlmostEqual(server._correlation([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]), 1.0)
        self.assertAlmostEqual(server._correlation([1.0, 2.0, 3.0], [6.0, 4.0, 2.0]), -1.0)


class CsvLoaderValidationTests(unittest.TestCase):
    def test_loader_skips_invalid_rows_sorts_dates_and_keeps_latest_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            first = date(2025, 1, 1)
            with open(fp, "w", encoding="utf-8") as handle:
                handle.write("Date,Close,Volume\n")
                for i in range(300):
                    day = (first + __import__("datetime").timedelta(days=i)).isoformat()
                    handle.write(f"{day},100,1000\n")
                handle.write("not-a-date,120,1000\n")
                handle.write("2025-01-01,nan,1000\n")
                handle.write("2025-01-01,101,broken\n")
                handle.write("2025-01-01,102,1200\n")
            with patch.object(server, "DATA_DIR", td):
                loaded = server.csv_prices()
            self.assertIsNotNone(loaded)
            dates, prices, volumes, groups, source = loaded
            self.assertEqual(source, "CSV")
            self.assertEqual(len(dates), 300)
            self.assertEqual(prices["BBCA"][0], 102.0)
            self.assertEqual(volumes["BBCA"][0], 1200.0)
            self.assertEqual(groups["IDX"], ["BBCA"])

    def test_loader_aligns_symbols_on_common_trading_dates(self):
        with tempfile.TemporaryDirectory() as td:
            start = date(2025, 1, 1)
            for symbol, offset, base in (("BBCA", 0, 100), ("BBRI", 1, 200)):
                fp = os.path.join(td, f"{symbol}.JK.csv")
                with open(fp, "w", encoding="utf-8") as handle:
                    handle.write("Date,Close,Volume\n")
                    for i in range(301):
                        day = (start + __import__("datetime").timedelta(days=i + offset)).isoformat()
                        handle.write(f"{day},{base + i},1000\n")
            with patch.object(server, "DATA_DIR", td):
                loaded = server.csv_prices()
            self.assertIsNotNone(loaded)
            dates, prices, volumes, groups, source = loaded
            self.assertEqual(source, "CSV")
            self.assertEqual(len(dates), 300)
            self.assertEqual(dates[0], start + __import__("datetime").timedelta(days=1))
            self.assertEqual(prices["BBCA"][0], 101.0)
            self.assertEqual(prices["BBRI"][0], 200.0)
            self.assertEqual(groups["IDX"], ["BBCA", "BBRI"])

    def test_loader_reports_csv_with_no_valid_rows_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            with open(fp, "w", encoding="utf-8") as handle:
                handle.write("Date,Close,Volume\ninvalid,NaN,10\n2025-01-01,-5,20\n")
            with patch.object(server, "DATA_DIR", td):
                loaded = server.csv_prices()
            self.assertIsNone(loaded)
            self.assertTrue(any("BBCA" in item for item in server.DROPPED))


class QuotaReservationTests(unittest.TestCase):
    def test_concurrent_reservations_never_exceed_local_budget(self):
        from concurrent.futures import ThreadPoolExecutor

        with tempfile.TemporaryDirectory() as td:
            usage_file = os.path.join(td, "usage.json")
            def reserve():
                try:
                    return zapi._reserve_request()
                except zapi.ZapiError:
                    return None
            with patch.object(zapi, "USAGE_FILE", usage_file), patch.object(zapi, "budget", return_value=3):
                with ThreadPoolExecutor(max_workers=12) as pool:
                    results = list(pool.map(lambda _: reserve(), range(12)))
                self.assertEqual(sum(x is not None for x in results), 3)
                self.assertEqual(zapi.usage()["count"], 3)


class HistoryMergeTests(unittest.TestCase):
    def test_backfill_merges_new_dates_and_preserves_existing_dates(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            with open(fp, "w", encoding="utf-8") as f:
                f.write("Date,Close,Volume\n")
                f.write("2026-01-02,100,1000\n")
                f.write("2026-01-05,105,1200\n")
            count = zapi._write_history(fp, [
                ("2026-01-05", 106, 1300),
                ("2026-01-06", 107, 1400),
            ])
            with open(fp, encoding="utf-8") as f:
                rows = f.read().splitlines()
            self.assertEqual(count, 3)
            self.assertEqual(rows, [
                "Date,Close,Volume",
                "2026-01-02,100.0,1000.0",
                "2026-01-05,106.0,1300.0",
                "2026-01-06,107.0,1400.0",
            ])

    def test_invalid_provider_values_do_not_replace_valid_history(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            with open(fp, "w", encoding="utf-8") as f:
                f.write("Date,Close,Volume\n")
                f.write("2026-01-02,100,1000\n")
            count = zapi._write_history(fp, [
                ("2026-01-02", float("nan"), 2000),
                ("2026-01-03", -1, 2000),
                ("2026-01-04", 102, float("inf")),
            ])
            with open(fp, encoding="utf-8") as f:
                rows = f.read().splitlines()
            self.assertEqual(count, 1)
            self.assertEqual(rows, ["Date,Close,Volume", "2026-01-02,100.0,1000.0"])

    def test_backfill_refuses_unrecognized_existing_csv_without_changing_it(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "BBCA.JK.csv")
            original = "timestamp,price\n2026-01-02,100\n"
            with open(fp, "w", encoding="utf-8") as f:
                f.write(original)
            with self.assertRaises(zapi.ZapiError):
                zapi._write_history(fp, [("2026-01-03", 101, 1100)])
            with open(fp, encoding="utf-8") as f:
                self.assertEqual(f.read(), original)


class LiveMarketSnapshotTests(unittest.TestCase):
    def test_market_summary_sends_one_multi_symbol_request(self):
        expected = {"items": [{"code": "BBCA", "lastPrice": 9000}]}
        with patch.object(zapi, "call", return_value=expected) as mocked:
            result = zapi.market_summary(["bbca", "BBRI", "BBCA"])
        self.assertEqual(result, expected)
        mocked.assert_called_once_with(
            "finance:pluang/summary",
            {"codes": "BBCA,BBRI"},
            ttl=30,
            timeout=30,
        )

    def test_server_snapshot_parses_provider_values_and_timestamp(self):
        provider = {"items": [{
            "code": "BBCA", "lastPrice": 9100, "previousClose": 9000,
            "bid": 9090, "ask": 9110, "open": 9000, "high": 9150,
            "low": 8990, "volume": 123456,
        }]}
        with patch.object(zapi, "market_summary", return_value=provider), \
             patch.object(zapi, "usage", return_value={"count": 12}), \
             patch.object(zapi, "budget", return_value=500):
            result = server.zapi_market({"codes": ["BBCA"]})
        self.assertTrue(result["ok"])
        self.assertEqual(result["source"], "ZAPI · Pluang")
        self.assertEqual(result["rows"][0]["last"], 9100)
        self.assertAlmostEqual(result["rows"][0]["change_pct"], 100 / 90, places=5)
        self.assertTrue(result["received_at"].endswith("+07:00"))

    def test_server_rejects_unknown_symbols_before_provider_call(self):
        with patch.object(zapi, "market_summary") as mocked:
            result = server.zapi_market({"codes": ["NOTASTOCK"]})
        self.assertIn("error", result)
        mocked.assert_not_called()

    def test_provider_error_is_returned_not_replaced_with_simulation(self):
        with patch.object(zapi, "market_summary", side_effect=zapi.ZapiError("key ditolak")):
            result = server.zapi_market({"codes": ["BBCA"]})
        self.assertEqual(result, {"error": "key ditolak"})


class OrderFlowOptionalBrokerTests(unittest.TestCase):
    def test_orderflow_keeps_book_and_tape_when_optional_broker_summary_fails(self):
        import orderflow

        book = {"bids": [[9000, 100], [8990, 80]], "asks": [[9010, 90], [9020, 70]]}
        with patch.object(orderflow, "get_zapi", return_value=(book, [], {}, {}, False, "broker endpoint unavailable")):
            result = orderflow.get("BBCA", 9000, source="zapi")

        self.assertEqual(result["src"], "ZAPI")
        self.assertEqual(result["book"], book)
        self.assertEqual(result["brk"], None)
        self.assertEqual(result["brk_error"], "broker endpoint unavailable")



class YahooFinanceMonitorTests(unittest.TestCase):
    def setUp(self):
        server._YAHOO_CACHE.clear()

    def test_yahoo_chart_uses_intraday_candles_and_exposes_timestamp(self):
        now = int(datetime.now(zapi.WIB).timestamp())
        payload = {
            "chart": {"result": [{
                "meta": {"chartPreviousClose": 98, "exchangeDataDelayedBy": 10, "marketState": "REGULAR"},
                "timestamp": [now - 120, now - 60],
                "indicators": {"quote": [{
                    "close": [100, 101], "high": [101, 102], "low": [99, 100], "volume": [1000, 1200]
                }]}
            }], "error": None}
        }
        response = io.BytesIO(json.dumps(payload).encode())
        with patch.object(server.urllib.request, "urlopen", return_value=response):
            row = server.yahoo_chart_one("BBCA")
        self.assertEqual(row["ticker"], "BBCA.JK")
        self.assertEqual(row["last"], 101)
        self.assertEqual(row["hi5"], 102)
        self.assertEqual(row["lo5"], 99)
        self.assertEqual(row["delay_minutes"], 10)
        self.assertEqual(row["status"], "DELAYED")
        self.assertIn("last_at", row)
        self.assertAlmostEqual(row["change_pct"], (101 / 98 - 1) * 100)

    def test_yahoo_market_rejects_invalid_symbols(self):
        result = server.yahoo_market({"codes": ["IHSG,INVALID"]})
        self.assertFalse(result["ok"])
        self.assertIn("error", result)

    def test_yahoo_market_reports_provider_errors_without_fallback(self):
        with patch.object(server, "yahoo_chart_one", side_effect=OSError("provider unavailable")):
            result = server.yahoo_market({"codes": ["BBCA"]})
        self.assertFalse(result["ok"])
        self.assertEqual(result["errors"][0]["code"], "BBCA")
        self.assertIn("provider unavailable", result["errors"][0]["error"])

    def test_yahoo_market_preserves_requested_symbol_order(self):
        fake = lambda code: {"code": code, "last": 100, "last_at": "2026-12-03T10:00:00+07:00"}
        with patch.object(server, "yahoo_chart_one", side_effect=fake):
            result = server.yahoo_market({"codes": ["BBRI,BBCA"]})
        self.assertEqual([row["code"] for row in result["rows"]], ["BBRI", "BBCA"])


if __name__ == "__main__":
    unittest.main()


class YahooMonitorPresentationTests(unittest.TestCase):
    def test_monitor_never_labels_historical_fallback_as_live_quote(self):
        index_path = os.path.join(ROOT, "index.html")
        with open(index_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("function renderYahooUnavailable(message)", html)
        self.assertIn("Nilai harga historis/simulasi sengaja tidak ditampilkan sebagai harga terkini.", html)
        self.assertIn("setTimeout(refreshYahooMonitor,250)", html)
        self.assertIn("Buka Streamlit app", html)
        self.assertIn("function openStreamlitTerminal()", html)

    def test_closed_market_quote_can_still_be_marked_stale_by_age(self):
        server_row = open(os.path.join(ROOT, "server.py"), encoding="utf-8").read()
        self.assertIn('status": "STALE" if age > (delay + 15) * 60', server_row)



class StreamlitReleaseTests(unittest.TestCase):
    def test_streamlit_app_uses_the_existing_yahoo_engine(self):
        app_path = os.path.join(ROOT, "streamlit_app.py")
        with open(app_path, encoding="utf-8") as f:
            app = f.read()
        self.assertIn("engine.yahoo_market", app)
        self.assertIn("engine.payload(qbase())", app)
        for feature in ("engine.compare(q)", "engine.universe(q)", "engine.walkforward(q)", "engine.portfolio(q)", "engine.pwf(q)", "engine.mwf(q)", "engine.montecarlo(q)", "engine.stress(q)", "engine.orderflow_api(q)", "engine.zapi_status()", "engine.zapi_test()", "engine.zapi_sync_start(", "engine.zapi_market("):
            self.assertIn(feature, app)
        self.assertIn("Strategy Comparison", app)
        self.assertIn("Multi-stock WF", app)
        self.assertIn("Monte Carlo", app)
        self.assertIn("Stress Test", app)
        self.assertIn("Streamlit Community Cloud", app)

    def test_streamlit_monitor_does_not_fall_back_to_simulated_quotes(self):
        app_path = os.path.join(ROOT, "streamlit_app.py")
        with open(app_path, encoding="utf-8") as f:
            app = f.read()
        self.assertIn("Intraday Yahoo Finance feed terpisah", app)
        self.assertNotIn("engine.sim_prices()", app)
        self.assertIn("Market monitor dan screener disembunyikan karena engine masih memakai harga simulasi/hardcoded", app)

    def test_frontend_has_no_render_backend_endpoint(self):
        config_path = os.path.join(ROOT, "qt-api-config.js")
        with open(config_path, encoding="utf-8") as f:
            config = f.read()
        self.assertNotIn("onrender.com", config)
        self.assertIn('window.QT_API_BASE = "";', config)
        self.assertIn("QT_STREAMLIT_APP_URL", config)


class DynamicMarketUniverseTests(unittest.TestCase):
    def test_idx_primary_endpoint_nested_data_envelope(self):
        payload = {"data":{"data":[{"StockCode":"BBCA","StockName":"Bank Central Asia"},
                                  {"StockCode":"BBRI","StockName":"Bank Rakyat Indonesia"}],
                           "recordsTotal":2}}
        self.assertEqual([row["StockCode"] for row in market_universe._records(payload)],
                         ["BBCA","BBRI"])

    def test_nasdaq_and_otherlisted_parser_filters_test_issues_and_etfs(self):
        nasdaq = "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\nAAPL|Apple Inc.|Q|N|N|100|N|N\nFAKE|Fake Test Inc.|Q|Y|N|100|N|N\nFUND|Example ETF|Q|N|N|100|Y|N\n"
        other = "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\nBRK.B|Berkshire Hathaway Inc.|N|BRK.B|N|100|N|BRK.B\n"
        with tempfile.TemporaryDirectory() as td, patch.object(market_universe, "_get", side_effect=[
            json.dumps({"data":[{"StockCode":"BBCA","StockName":"Bank Central Asia Tbk."}]}),
            nasdaq, other
        ]):
            result = market_universe.refresh_market_universe(td)
            self.assertEqual([x["symbol"] for x in result["IDX"]], ["BBCA"])
            self.assertIn("AAPL", [x["symbol"] for x in result["USA"]])
            self.assertIn("BRK.B", [x["symbol"] for x in result["USA"]])
            self.assertNotIn("FAKE", [x["symbol"] for x in result["USA"]])
            self.assertNotIn("FUND", [x["symbol"] for x in result["USA"]])

    def test_dynamic_registry_maps_idx_and_us_yahoo_tickers(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, market_universe.FILE_NAME), "w", encoding="utf-8") as handle:
                json.dump({"IDX":[{"symbol":"BBCA","yahoo_ticker":"BBCA.JK"}],
                           "USA":[{"symbol":"BRK.B","yahoo_ticker":"BRK-B"}]}, handle)
            with patch.object(server, "DATA_DIR", td):
                self.assertEqual(server.yahoo_history_ticker("BBCA"), "BBCA.JK")
                self.assertEqual(server.yahoo_history_ticker("BRK.B"), "BRK-B")

    def test_full_universe_screener_reads_each_symbol_without_shared_date_intersection(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, market_universe.FILE_NAME), "w", encoding="utf-8") as handle:
                json.dump({"IDX":[{"symbol":"BBCA"},{"symbol":"IPO1"}]}, handle)
            for symbol, count in (("BBCA", 320), ("IPO1", 220)):
                with open(os.path.join(td, symbol + ".JK.csv"), "w", encoding="utf-8") as handle:
                    handle.write("Date,Close,Volume\n")
                    for i in range(count):
                        day = date(2025, 1, 1) + __import__("datetime").timedelta(days=i)
                        handle.write(f"{day.isoformat()},{100+i*0.1},1000\n")
            with patch.object(server, "DATA_DIR", td):
                result = server.screen_full_universe("IDX")
            self.assertEqual(result["requested"], 2)
            self.assertEqual(result["eligible"], 2)
            self.assertEqual({row["symbol"] for row in result["rows"]}, {"BBCA","IPO1"})

    def test_quantitative_matrix_returns_grid_and_pairwise_correlation(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, market_universe.FILE_NAME), "w", encoding="utf-8") as handle:
                json.dump({"IDX":[{"symbol":"AAA"},{"symbol":"BBB"}]}, handle)
            for symbol, multiplier in (("AAA",1.0),("BBB",1.4)):
                with open(os.path.join(td, symbol + ".JK.csv"), "w", encoding="utf-8") as handle:
                    handle.write("Date,Close,Volume\n")
                    for i in range(330):
                        price=100*multiplier + i*0.2*multiplier + ((i%9)-4)*0.03*multiplier
                        day = date(2025, 1, 1) + __import__("datetime").timedelta(days=i)
                        handle.write(f"{day.isoformat()},{price},10000\n")
            with patch.object(server, "DATA_DIR", td):
                result = server.quantitative_research_matrix(["AAA","BBB"],"IDX","sma")
            self.assertEqual(result["eligible_symbols"],2)
            self.assertEqual(len(result["grid"]),len(result["fast_values"]))
            self.assertEqual(len(result["correlation"]),2)
            self.assertEqual(len(result["correlation"][0]),2)


class YahooFinanceHistoricalImportTests(unittest.TestCase):
    def test_history_download_merges_daily_bars_into_idx_csv(self):
        with tempfile.TemporaryDirectory() as td:
            stamp1 = int(datetime(2025, 1, 2, 0, 0).timestamp())
            stamp2 = int(datetime(2025, 1, 3, 0, 0).timestamp())
            payload = {"chart": {"result": [{
                "meta": {"exchangeTimezoneName": "Asia/Jakarta"},
                "timestamp": [stamp1, stamp2],
                "indicators": {"quote": [{
                    "close": [9000, 9100], "volume": [1000, 1200]
                }]}
            }], "error": None}}
            response = io.BytesIO(json.dumps(payload).encode())
            with patch.object(server, "DATA_DIR", td), patch.object(server.urllib.request, "urlopen", return_value=response):
                result = server.yahoo_history_one("BBCA", "5y")
            self.assertEqual(result["symbol"], "BBCA")
            self.assertEqual(result["yahoo_ticker"], "BBCA.JK")
            self.assertEqual(result["bars_downloaded"], 2)
            self.assertEqual(result["last_close"], 9100.0)
            self.assertEqual(result["previous_close"], 9000.0)
            self.assertAlmostEqual(result["daily_change_pct"], (9100 / 9000 - 1) * 100)
            self.assertIn("last_close_date", result)
            self.assertIn("last_bar_note", result)
            with open(os.path.join(td, "BBCA.JK.csv"), encoding="utf-8") as handle:
                lines = handle.read().splitlines()
            self.assertEqual(lines[0], "Date,Close,Volume")
            self.assertEqual(len(lines), 3)
            self.assertIn(",9100.0,1200.0", lines[-1])

    def test_history_ticker_maps_idx_global_and_futures_symbols(self):
        self.assertEqual(server.yahoo_history_ticker("BBRI"), "BBRI.JK")
        self.assertEqual(server.yahoo_history_ticker("AAPL"), "AAPL")
        self.assertEqual(server.yahoo_history_ticker("BTC"), "BTC-USD")
        self.assertEqual(server.yahoo_history_ticker("NQ"), "NQ=F")
        # Symbols remain downloadable even when the active CSV dataset contains only a subset.
        with patch.object(server, "GROUPS", {"IDX": ["BBCA"], "Global": []}):
            self.assertEqual(server.yahoo_history_ticker("ANTM"), "ANTM.JK")
        with self.assertRaises(ValueError):
            server.yahoo_history_ticker("UNKNOWN_SYMBOL")

    def test_history_sync_rejects_empty_and_reloads_after_success(self):
        empty = server.yahoo_history_sync({"codes": ["INVALID"]})
        self.assertFalse(empty["ok"])
        self.assertIn("error", empty)
        fake = {"symbol": "BBCA", "bars_downloaded": 300, "bars_saved": 300}
        with patch.object(server, "yahoo_history_one", return_value=fake), patch.object(server, "reload_data") as reload:
            result = server.yahoo_history_sync({"codes": ["BBCA"], "period": ["5y"]})
        self.assertTrue(result["ok"])
        reload.assert_called_once()
        self.assertEqual(result["rows"][0]["symbol"], "BBCA")

    def test_idx_screener_returns_indonesian_equities_from_loaded_csv(self):
        prices = [100.0 + i * 0.2 + (i % 7) * 0.05 for i in range(300)]
        with patch.object(server, "GROUPS", {"IDX": ["BBCA", "BBRI"], "Global": ["BTC"]}), \
             patch.object(server, "PRICES", {"BBCA": prices, "BBRI": prices, "BTC": prices}), \
             patch.object(server, "VOL", {"BBCA": [1000.0] * 300, "BBRI": [1200.0] * 300}):
            rows = server.screen("IDX")
        self.assertEqual({row["s"] for row in rows}, {"BBCA", "BBRI"})
        self.assertTrue(all(row["last"] > 0 for row in rows))

    def test_streamlit_exposes_yahoo_historical_download_without_zapi(self):
        app_path = os.path.join(ROOT, "streamlit_app.py")
        with open(app_path, encoding="utf-8") as handle:
            app = handle.read()
        self.assertIn("Yahoo History", app)
        self.assertIn("engine.yahoo_history_sync", app)
        self.assertIn("Tidak memerlukan ZAPI_KEY", app)
        self.assertIn("Refresh Yahoo daily close + reload engine", app)
        self.assertIn("Yahoo daily close", app)
        self.assertIn("Refresh Yahoo data + run screener", app)
        self.assertIn("Run screener from loaded Yahoo CSV", app)
        self.assertIn('group_labels={"Saham Indonesia (IDX)":"IDX","Global / Crypto":"Global"}', app)
        self.assertIn('default_group=available_groups.index("Saham Indonesia (IDX)")', app)
        self.assertIn('key="screen_group_v2"', app)
        self.assertIn('st.dataframe(frame.astype(str)', app)
        self.assertIn("engine.SRC != \"CSV\"", app)
        self.assertIn("st.rerun()", app)
        self.assertIn("Update ALL market symbols from Yahoo Finance", app)
        self.assertIn("universe_codes[i:i + 30]", app)
        self.assertIn("list(engine.IDX.keys()) + list(engine.LQ45) + list(engine.GLOBAL.keys())", app)
        self.assertIn("yahoo_universe = list(dict.fromkeys(list(engine.IDX.keys()) + list(engine.LQ45) + list(engine.GLOBAL.keys())))", app)
        self.assertIn("DATA PASAR BELUM AKTIF", app)
        self.assertIn("engine.reload_data()", app)
        self.assertIn("market_status = engine.market_data_status()", app)
        self.assertIn("disabled=not market_ready", app)
        self.assertIn("Yahoo Finance provenance", app)
        self.assertIn('str(d.get("src", "")).upper() == "SIMULASI"', app)


class YahooManifestTests(unittest.TestCase):
    def test_yahoo_download_records_symbol_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            stamp1 = int(datetime(2025, 1, 2, 0, 0).timestamp())
            stamp2 = int(datetime(2025, 1, 3, 0, 0).timestamp())
            payload = {"chart": {"result": [{
                "meta": {"exchangeTimezoneName": "Asia/Jakarta"},
                "timestamp": [stamp1, stamp2],
                "indicators": {"quote": [{"close": [9000, 9100], "volume": [1000, 1200]}]}
            }], "error": None}}
            with patch.object(server, "DATA_DIR", td), patch.object(server.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(payload).encode())):
                row = server.yahoo_history_one("BBCA", "5y")
                manifest = server.yahoo_manifest()
            self.assertEqual(manifest["provider"], "Yahoo Finance")
            self.assertEqual(manifest["symbols"]["BBCA"]["ticker"], "BBCA.JK")
            self.assertEqual(manifest["symbols"]["BBCA"]["last_close_date"], row["last_close_date"])
    def test_http_analytics_routes_are_locked_when_source_is_simulated(self):
        source = open(os.path.join(ROOT, "server.py"), encoding="utf-8").read()
        self.assertIn('if SRC != "CSV":', source)
        self.assertIn('code=503', source)
    def test_backtest_csv_uses_adjusted_close_but_reports_raw_market_close(self):
        with tempfile.TemporaryDirectory() as td:
            stamp1 = int(datetime(2025, 1, 2, 0, 0).timestamp())
            stamp2 = int(datetime(2025, 1, 3, 0, 0).timestamp())
            payload = {"chart": {"result": [{
                "meta": {"exchangeTimezoneName": "Asia/Jakarta"},
                "timestamp": [stamp1, stamp2],
                "indicators": {
                    "quote": [{"close": [9000, 9100], "volume": [1000, 1200]}],
                    "adjclose": [{"adjclose": [8800, 8900]}],
                }
            }], "error": None}}
            with patch.object(server, "DATA_DIR", td), patch.object(server.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(payload).encode())):
                row = server.yahoo_history_one("BBCA", "5y")
            self.assertEqual(row["last_close"], 9100.0)
            self.assertEqual(row["last_adjusted_close"], 8900.0)
            self.assertAlmostEqual(row["daily_change_pct"], (9100 / 9000 - 1) * 100)
            with open(os.path.join(td, "BBCA.JK.csv"), encoding="utf-8") as handle:
                self.assertIn(",8900.0,1200.0", handle.read())

