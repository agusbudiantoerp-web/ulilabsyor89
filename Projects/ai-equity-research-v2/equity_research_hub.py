"""Unified 14-module Equity Research workspace.

The hub composes existing research engines. It does not fabricate missing
fundamentals, peer multiples, analyst catalysts, or bank regulatory metrics.
"""
from __future__ import annotations

import math
import pandas as pd
import streamlit as st

from engine import analyze_equity, dcf_sensitivity, is_bank
from technical_intelligence import add_indicators
from historical_ui import render_historical_analysis
from reports import make_excel_report, make_pdf_report


MODULES = [
    "1 Company Overview",
    "2 Fundamental Analysis",
    "3 Financial Quality",
    "4 Technical Intelligence",
    "5 Historical Analysis",
    "6 Comparable Valuation",
    "7 DCF Valuation",
    "8 Multi-Stage DCF",
    "9 Bank Valuation",
    "10 Scenario Analysis",
    "11 Sensitivity Analysis",
    "12 Risk Assessment",
    "13 Investment Thesis",
    "14 Research Report",
]


def _fmt(value, suffix="", digits=2):
    try:
        number = float(value)
        if not math.isfinite(number):
            return "N/A"
        return f"{number:,.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return "N/A"


def _ratio(ratios, *keys):
    for key in keys:
        value = ratios.get(key)
        try:
            number = float(value)
            if math.isfinite(number):
                return number
        except (TypeError, ValueError):
            continue
    return None


def _show_frame(frame, label):
    if isinstance(frame, pd.DataFrame) and not frame.empty:
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info(f"{label} belum tersedia dari sumber data saat ini.")


def _statement_series(statement, aliases):
    if not isinstance(statement, pd.DataFrame) or statement.empty:
        return None
    normalized = {str(index).strip().lower(): index for index in statement.index}
    selected = None
    for alias in aliases:
        key = str(alias).strip().lower()
        if key in normalized:
            selected = normalized[key]
            break
        selected = next(
            (index for index in statement.index if key in str(index).strip().lower()),
            None,
        )
        if selected is not None:
            break
    if selected is None:
        return None
    row = statement.loc[selected]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]
    return pd.to_numeric(row, errors="coerce")


def render_equity_research_hub(
    data: dict,
    dcf: dict | None = None,
    multistage_dcf: dict | None = None,
    bank_valuation: dict | None = None,
    scenario_result: dict | None = None,
    years: int = 5,
    fx_rate: float | None = None,
):
    """Render the agreed 14 research modules using one shared analysis snapshot."""
    if not isinstance(data, dict):
        st.info("Jalankan analisis saham terlebih dahulu.")
        return

    ticker = str(data.get("ticker") or "UNKNOWN")
    ratios = data.get("ratios") or {}
    history = data.get("history")
    st.markdown("### Integrated Equity Research Modules")
    st.caption(
        "Satu snapshot data digunakan lintas modul. Angka yang tidak tersedia "
        "ditandai N/A dan tidak diganti dengan estimasi tersembunyi."
    )
    tabs = st.tabs(MODULES)

    # 1. Company Overview
    with tabs[0]:
        st.subheader(f"{data.get('company', ticker)} · {ticker}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Latest price", f"{_fmt(data.get('price'))} {data.get('currency', '')}")
        c2.metric("Daily change", _fmt(data.get("change_pct"), "%"))
        c3.metric("Market cap", _fmt(ratios.get("Market capitalization")))
        c4.metric("Shares outstanding", _fmt(ratios.get("Shares outstanding"), " shares", 0))
        st.write({
            "Market": data.get("market"),
            "Exchange": data.get("exchange"),
            "Sector": data.get("sector"),
            "Industry": data.get("industry"),
            "Quote currency": data.get("quote_currency"),
            "Financial currency": data.get("financial_currency"),
            "Price date": data.get("latest_price_date"),
            "Income statement period": data.get("latest_financial_period"),
            "Balance sheet period": data.get("latest_balance_period"),
            "Cash-flow period": data.get("latest_cashflow_period"),
            "Data source": data.get("data_source"),
            "Shares source": data.get("shares_outstanding_source"),
            "Shares validation": ratios.get("Shares validation status"),
            "Fundamental freshness": data.get("fundamental_freshness_status"),
            "Price-to-fundamentals gap (days)": data.get("fundamental_gap_days"),
        })
        for warning in data.get("data_quality_warnings") or []:
            st.warning(warning)

        st.divider()
        st.markdown("#### Company profile & business")
        profile = data.get("company_profile") or {}
        profile_left, profile_right = st.columns([2, 1])
        with profile_left:
            summary = profile.get("business_summary")
            if summary:
                st.write(summary)
            else:
                st.info("Deskripsi kegiatan usaha belum tersedia dari metadata provider. Gunakan profil dan laporan tahunan resmi emiten.")
        with profile_right:
            st.write({
                "Website": profile.get("website") or "N/A",
                "Phone": profile.get("phone") or "N/A",
                "Address": profile.get("address") or "N/A",
                "Full-time employees": profile.get("full_time_employees") or "N/A",
                "Founded": profile.get("founded_year") or "N/A",
                "Profile source": profile.get("source") or "N/A",
            })

        st.markdown("#### Direksi / pejabat perusahaan yang tersedia dari provider")
        officers = data.get("company_officers")
        _show_frame(officers, "Daftar direksi/pejabat perusahaan")
        st.caption(
            "Jabatan yang ditampilkan mengikuti metadata provider dan belum tentu "
            "mencakup seluruh Direksi serta Dewan Komisaris. Cocokkan nama, jabatan, "
            "dan masa jabatan dengan situs resmi emiten/laporan tahunan terbaru."
        )

        st.markdown("#### Pemegang saham institusi / reksa dana yang dilaporkan di atas 1%")
        shareholders = data.get("major_shareholders")
        _show_frame(shareholders, "Pemegang saham di atas 1%")
        st.warning(
            data.get("ownership_data_note")
            or "Data kepemilikan provider tidak menggantikan daftar pemegang saham resmi emiten."
        )

    # 2. Fundamental Analysis
    with tabs[1]:
        st.subheader("Financial statements and key ratios")
        fundamental_rows = [
            {"Metric": key, "Value": value}
            for key, value in ratios.items()
            if not isinstance(value, (dict, list, tuple))
        ]
        _show_frame(pd.DataFrame(fundamental_rows), "Fundamental metrics")
        statements = data.get("statements") or {}
        for statement_key, statement_label in (
            ("income_statement", "Income Statement"),
            ("balance_sheet", "Balance Sheet"),
            ("cash_flow", "Cash Flow Statement"),
        ):
            with st.expander(statement_label):
                frame = statements.get(statement_key)
                if isinstance(frame, pd.DataFrame) and not frame.empty:
                    st.dataframe(frame, use_container_width=True)
                else:
                    st.info(f"{statement_label} belum tersedia.")
        st.caption(
            "Rasio dan nilai fundamental mengikuti mata uang serta periode "
            "laporan yang ditampilkan pada Company Overview. Raw statements "
            "are shown in provider-native units and reporting periods."
        )

    # 3. Financial Quality
    with tabs[2]:
        st.subheader("Earnings quality and cash conversion")
        net_income = _ratio(ratios, "Net income attributable to parent", "Net income")
        cfo = _ratio(ratios, "Operating cash flow")
        fcfe = _ratio(ratios, "FCFE")
        fcfe_proxy = _ratio(ratios, "FCFE proxy")
        debt = _ratio(ratios, "Total debt")
        cash = _ratio(ratios, "Cash and equivalents")
        ebitda = _ratio(ratios, "Normalized EBITDA", "EBITDA")
        equity = _ratio(ratios, "Total stockholders equity")
        average_assets = _ratio(ratios, "Average total assets")
        quality = [
            {"Metric": "Operating cash flow / Net income", "Value": cfo / net_income if cfo is not None and net_income not in (None, 0) else None, "Interpretation": "Cash conversion; compare across multiple periods."},
            {"Metric": "FCFE / Net income", "Value": fcfe / net_income if fcfe is not None and net_income not in (None, 0) else None, "Interpretation": "Cash flow to equity after disclosed net borrowing; only calculated when debt issuance and repayments are available."},
            {"Metric": "FCFE proxy / Net income", "Value": fcfe_proxy / net_income if fcfe_proxy is not None and net_income not in (None, 0) else None, "Interpretation": "OCF less CAPEX proxy; excludes net borrowing and is not complete FCFE."},
            {"Metric": "Net debt / EBITDA", "Value": (debt - cash) / ebitda if debt is not None and cash is not None and ebitda not in (None, 0) else None, "Interpretation": "Leverage indicator; not meaningful for all sectors."},
            {"Metric": "Calculated ROE (%)", "Value": _ratio(ratios, "Calculated ROE (%)"), "Interpretation": "Reported net income divided by average equity."},
            {"Metric": "Accruals / Average assets", "Value": (net_income - cfo) / average_assets if net_income is not None and cfo is not None and average_assets not in (None, 0) else None, "Interpretation": "Higher positive accrual intensity can indicate weaker cash earnings; interpret with sector and accounting context."},
            {"Metric": "Debt / Equity", "Value": _ratio(ratios, "Debt to equity"), "Interpretation": "Source-defined leverage ratio; confirm its unit."},
        ]
        _show_frame(pd.DataFrame(quality), "Financial quality metrics")
        statements = data.get("statements") or {}
        net_income_series = _statement_series(
            statements.get("income_statement"),
            ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operations"],
        )
        cfo_series = _statement_series(
            statements.get("cash_flow"),
            ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
        )
        capex_series = _statement_series(
            statements.get("cash_flow"),
            ["Capital Expenditure", "Capital Expenditures", "Capital Expenditure Reported"],
        )
        assets_series = _statement_series(
            statements.get("balance_sheet"),
            ["Total Assets"],
        )
        if net_income_series is not None and cfo_series is not None:
            trend = pd.DataFrame({
                "Net income": net_income_series,
                "Operating cash flow": cfo_series,
            })
            if capex_series is not None:
                trend["FCFE proxy"] = cfo_series - capex_series.abs()
                trend["FCFE proxy / Net income"] = trend["FCFE proxy"] / trend["Net income"].replace(0, float("nan"))
            trend["CFO / Net income"] = trend["Operating cash flow"] / trend["Net income"].replace(0, pd.NA)
            if assets_series is not None:
                trend["Average assets"] = (assets_series + assets_series.shift(1)) / 2
                trend["Accruals / Average assets"] = (
                    trend["Net income"] - trend["Operating cash flow"]
                ) / trend["Average assets"].replace(0, float("nan"))
            trend.index.name = "Reporting period"
            trend = trend.sort_index()
            st.markdown("#### Historical cash conversion and accrual trend")
            st.dataframe(trend, use_container_width=True)
            chart_columns = [column for column in ("CFO / Net income", "FCFE proxy / Net income", "Accruals / Average assets") if column in trend.columns]
            if chart_columns:
                st.line_chart(trend[chart_columns], height=220)
        else:
            st.info("Historical earnings-quality trend belum dapat dihitung karena statement period rows tidak lengkap.")
        st.warning(
            "Financial Quality merupakan diagnostic screen. Rasio historis dihitung dari baris laporan provider yang tersedia; "
            "verifikasi klasifikasi dan restatement terhadap laporan resmi emiten."
        )

    # 4. Technical Intelligence
    with tabs[3]:
        st.subheader("Price trend and technical indicators")
        if isinstance(history, pd.DataFrame) and not history.empty:
            frame = history.copy()
            if "Date" in frame.columns:
                frame = frame.set_index(pd.to_datetime(frame["Date"], errors="coerce"))
                frame = frame.drop(columns=["Date"], errors="ignore")
            indicators = add_indicators(frame)
            latest = indicators.iloc[-1]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("RSI 14", _fmt(latest.get("RSI14")))
            c2.metric("SMA 20", _fmt(latest.get("SMA20")))
            c3.metric("SMA 50", _fmt(latest.get("SMA50")))
            c4.metric("ATR 14", _fmt(latest.get("ATR14")))
            chart_cols = [c for c in ("Close", "SMA20", "SMA50", "SMA200", "EMA9", "EMA21", "EMA55") if c in indicators.columns]
            if chart_cols:
                st.line_chart(indicators[chart_cols].tail(260), height=320)
            if {"MACD", "MACD_SIGNAL"}.issubset(indicators.columns):
                st.line_chart(indicators[["MACD", "MACD_SIGNAL", "MACD_HIST"]].tail(260), height=180)
            st.caption("Indikator dihitung dari OHLCV pada snapshot yang sama; bukan sinyal eksekusi order.")
        else:
            st.info("OHLCV historis belum tersedia.")

    # 5. Historical Analysis
    with tabs[4]:
        st.subheader("Historical Financial Analysis · shared research snapshot")
        st.caption(
            "Menggunakan laporan historis dari snapshot analisis yang sama untuk IDX dan US. "
            "Jumlah tahun mengikuti ketersediaan laporan provider; data yang tidak tersedia tidak diinterpolasi."
        )
        statements = data.get("statements") or {}
        historical_specs = [
            ("Revenue", "income_statement", ["Total Revenue", "Operating Revenue"]),
            ("EBITDA", "income_statement", ["EBITDA"]),
            ("EBIT", "income_statement", ["EBIT", "Operating Income"]),
            ("Net income", "income_statement", ["Net Income Common Stockholders", "Net Income", "Net Income From Continuing Operation Net Minority Interest"]),
            ("Operating cash flow", "cash_flow", ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]),
            ("Capital expenditure", "cash_flow", ["Capital Expenditure", "Capital Expenditures"]),
            ("Free cash flow", "cash_flow", ["Free Cash Flow"]),
            ("Total assets", "balance_sheet", ["Total Assets"]),
            ("Total equity", "balance_sheet", ["Common Stock Equity", "Stockholders Equity", "Total Stockholder Equity", "Total Equity Gross Minority Interest"]),
            ("Total debt", "balance_sheet", ["Total Debt", "Long Term Debt And Capital Lease Obligation"]),
            ("Cash and equivalents", "balance_sheet", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
        ]
        period_values = {}
        metric_series = {}
        for metric_name, statement_key, aliases in historical_specs:
            series = _statement_series(statements.get(statement_key), aliases)
            if series is None:
                continue
            metric_series[metric_name] = series
            for period, value in series.items():
                try:
                    period_label = pd.Timestamp(period).date().isoformat()
                    numeric_value = pd.to_numeric(value, errors="coerce")
                    period_values.setdefault(period_label, {})[metric_name] = (
                        float(numeric_value) if pd.notna(numeric_value) else None
                    )
                except (TypeError, ValueError, OverflowError):
                    continue
        if not period_values:
            st.info("Laporan historis belum tersedia pada snapshot ini. Periksa kembali koneksi provider atau periode laporan.")
        else:
            historical_frame = pd.DataFrame([
                {"Reporting period": period, **values}
                for period, values in period_values.items()
            ])
            historical_frame["_sort"] = pd.to_datetime(historical_frame["Reporting period"], errors="coerce")
            historical_frame = historical_frame.sort_values("_sort").drop(columns="_sort")
            historical_frame = historical_frame.tail(10).reset_index(drop=True)
            st.metric("Available reporting periods", len(historical_frame))
            st.dataframe(historical_frame, use_container_width=True, hide_index=True)
            chart_metrics = [
                metric for metric in ("Revenue", "EBITDA", "EBIT", "Net income", "Operating cash flow", "Free cash flow")
                if metric in historical_frame.columns and pd.to_numeric(historical_frame[metric], errors="coerce").notna().any()
            ]
            if chart_metrics:
                chart = historical_frame.set_index("Reporting period")[chart_metrics].apply(pd.to_numeric, errors="coerce")
                st.markdown("#### Historical operating and cash-flow trend")
                st.line_chart(chart, height=300)
            st.caption(
                f"Financial currency: {data.get('financial_currency') or data.get('currency') or 'Unknown'} · "
                f"Source: {data.get('data_source') or 'Provider not specified'} · "
                "Nilai menggunakan satuan asli laporan keuangan."
            )
        for warning in data.get("data_quality_warnings") or []:
            st.warning(warning)

    # 6. Comparable Valuation
    with tabs[5]:
        st.subheader("Comparable company valuation")
        st.caption("Masukkan peer yang benar-benar sebanding dari sisi bisnis, geografi, dan model pendapatan.")
        peer_text = st.text_input("Peer tickers, separated by commas", key=f"peer_symbols_{ticker}", placeholder="Contoh: BBRI, BMRI")
        if st.button("Fetch peer multiples", key=f"fetch_peers_{ticker}"):
            peer_rows = []
            peers = [x.strip().upper() for x in peer_text.split(",") if x.strip()]
            for peer in peers[:8]:
                try:
                    peer_data = analyze_equity(peer, "5y", market=str(data.get("market") or "IDX"))
                    peer_ratios = peer_data.get("ratios") or {}
                    market_cap = _ratio(peer_ratios, "Market capitalization")
                    debt_value = _ratio(peer_ratios, "Total debt")
                    cash_value = _ratio(peer_ratios, "Cash and equivalents")
                    ebitda_value = _ratio(peer_ratios, "Normalized EBITDA", "EBITDA")
                    revenue_value = _ratio(peer_ratios, "Revenue")
                    same_currency = (
                        str(peer_data.get("quote_currency") or peer_data.get("currency") or "").upper()
                        == str(peer_data.get("financial_currency") or peer_data.get("currency") or "").upper()
                    )
                    enterprise_value = (
                        market_cap + debt_value - cash_value
                        if same_currency and market_cap is not None and debt_value is not None and cash_value is not None
                        else None
                    )
                    peer_rows.append({
                        "Ticker": peer_data.get("ticker"),
                        "Company": peer_data.get("company"),
                        "P/E": peer_ratios.get("Trailing P/E"),
                        "P/B": peer_ratios.get("Price to book"),
                        "EV/EBITDA": enterprise_value / ebitda_value if enterprise_value is not None and ebitda_value not in (None, 0) else None,
                        "EV/Sales": enterprise_value / revenue_value if enterprise_value is not None and revenue_value not in (None, 0) else None,
                        "ROE (%)": peer_ratios.get("ROE (%)"),
                        "Market cap": peer_ratios.get("Market capitalization"),
                        "Currency": peer_data.get("currency"),
                        "Source": peer_data.get("data_source"),
                    })
                except Exception as exc:
                    peer_rows.append({"Ticker": peer, "Status": f"Fetch failed: {type(exc).__name__}"})
            st.session_state[f"peer_results_{ticker}"] = peer_rows
        def _peer_multiples(peer_ratios):
            market_cap = _ratio(peer_ratios, "Market capitalization")
            debt_value = _ratio(peer_ratios, "Total debt")
            cash_value = _ratio(peer_ratios, "Cash and equivalents")
            ebitda_value = _ratio(peer_ratios, "Normalized EBITDA", "EBITDA")
            revenue_value = _ratio(peer_ratios, "Revenue")
            same_currency = (
                str(data.get("quote_currency") or data.get("currency") or "").upper()
                == str(data.get("financial_currency") or data.get("currency") or "").upper()
            )
            enterprise_value = (
                market_cap + debt_value - cash_value
                if same_currency and market_cap is not None and debt_value is not None and cash_value is not None
                else None
            )
            return {
                "EV/EBITDA": enterprise_value / ebitda_value if enterprise_value is not None and ebitda_value not in (None, 0) else None,
                "EV/Sales": enterprise_value / revenue_value if enterprise_value is not None and revenue_value not in (None, 0) else None,
            }
        current_row = {
            "Ticker": ticker,
            "Company": data.get("company"),
            "P/E": ratios.get("Trailing P/E"),
            "P/B": ratios.get("Price to book"),
            "ROE (%)": ratios.get("ROE (%)"),
            "Market cap": ratios.get("Market capitalization"),
            **_peer_multiples(ratios),
            "Currency": data.get("currency"),
            "Source": data.get("data_source"),
        }
        peer_rows = st.session_state.get(f"peer_results_{ticker}") or []
        rows = [current_row] + peer_rows
        peer_frame = pd.DataFrame(rows)
        if peer_rows:
            peer_pe = pd.to_numeric(pd.Series([row.get("P/E") for row in peer_rows]), errors="coerce").dropna()
            peer_pb = pd.to_numeric(pd.Series([row.get("P/B") for row in peer_rows]), errors="coerce").dropna()
            peer_summary = {
                "Ticker": "Peer median",
                "Company": f"{len(peer_rows)} peer observations",
                "P/E": float(peer_pe.median()) if not peer_pe.empty else None,
                "P/B": float(peer_pb.median()) if not peer_pb.empty else None,
                "EV/EBITDA": float(pd.to_numeric(pd.Series([row.get("EV/EBITDA") for row in peer_rows]), errors="coerce").dropna().median()) if not pd.to_numeric(pd.Series([row.get("EV/EBITDA") for row in peer_rows]), errors="coerce").dropna().empty else None,
                "EV/Sales": float(pd.to_numeric(pd.Series([row.get("EV/Sales") for row in peer_rows]), errors="coerce").dropna().median()) if not pd.to_numeric(pd.Series([row.get("EV/Sales") for row in peer_rows]), errors="coerce").dropna().empty else None,
                "Currency": "Multiple",
                "Source": "Median of supplied peers; analyst must validate comparability",
            }
            peer_frame = pd.concat([peer_frame, pd.DataFrame([peer_summary])], ignore_index=True)
        _show_frame(peer_frame, "Comparable valuation")
        st.warning("Peer multiples hanya dapat dibandingkan setelah ticker, periode, accounting basis, dan mata uang diverifikasi oleh analis.")

    # 7. DCF Valuation
    with tabs[6]:
        st.subheader("DCF valuation · FCFF / FCFE")
        if dcf and dcf.get("available"):
            c1, c2, c3 = st.columns(3)
            c1.metric("Cash-flow method", str(dcf.get("cash_flow_method")))
            c2.metric("Equity value / proxy", _fmt(dcf.get("equity_value")))
            c3.metric("Intrinsic value / share", f"{_fmt(dcf.get('intrinsic_value_per_share'))} {dcf.get('display_currency')}")
            if dcf.get("cash_flow_method") == "FCFF":
                st.metric("Enterprise value", _fmt(dcf.get("enterprise_value")))
            st.write({
                "Cash-flow source": dcf.get("cash_flow_source"),
                "Discount rate": dcf.get("discount_rate"),
                "Terminal value share (%)": dcf.get("terminal_value_share_pct"),
                "Shares outstanding": dcf.get("shares_outstanding"),
                "Net debt": dcf.get("net_debt"),
                "FX conversion applied": dcf.get("fx_conversion_applied"),
            })
            _show_frame(dcf.get("forecast"), "DCF forecast")
            for warning in dcf.get("model_warnings") or []:
                st.warning(warning)
            st.info(dcf.get("warning", ""))
        else:
            st.warning((dcf or {}).get("reason", "DCF belum dijalankan."))

    # 8. Multi-Stage DCF
    with tabs[7]:
        st.subheader("Three-stage DCF")
        if multistage_dcf and multistage_dcf.get("available"):
            status = multistage_dcf.get("review_status", "REVIEW REQUIRED")
            if status == "REVIEW REQUIRED":
                st.warning("MODEL PREVIEW AVAILABLE · REVIEW REQUIRED. Nilai dapat diperiksa, tetapi jangan diperlakukan sebagai valuasi terverifikasi sebelum rekonsiliasi EBITDA dan data sumber disetujui analis.")
            else:
                st.info("Model berhasil dihitung. Tetap lakukan pemeriksaan asumsi dan sumber sebelum keputusan investasi.")
            st.metric("Intrinsic value / share", _fmt(multistage_dcf.get("intrinsic_value_per_share")))
            st.write({
                "Review status": status,
                "EBITDA basis": multistage_dcf.get("ebitda_basis"),
                "EBITDA source": multistage_dcf.get("ebitda_source"),
                "EBITDA reported": multistage_dcf.get("ebitda_reported"),
                "EBITDA normalized": multistage_dcf.get("ebitda_normalized"),
                "EBITDA used": multistage_dcf.get("ebitda_used"),
            })
            _show_frame(multistage_dcf.get("forecast"), "Multi-Stage forecast")
            for warning in multistage_dcf.get("warnings") or []:
                st.warning(warning)
        else:
            st.warning((multistage_dcf or {}).get("reason", "Multi-Stage DCF belum tersedia; periksa input dan review flags."))

    # 9. Bank Valuation
    with tabs[8]:
        if is_bank(data):
            st.subheader("Bank valuation · Residual Income Model")
            if bank_valuation and bank_valuation.get("available"):
                st.metric("Intrinsic value / share", _fmt(bank_valuation.get("intrinsic_value_per_share"), f" {bank_valuation.get('currency', '')}"))
                st.metric("Data quality status", bank_valuation.get("data_quality_status", "REVIEW REQUIRED"))
                quality = bank_valuation.get("data_quality") or {}
                _show_frame(pd.DataFrame(quality.get("checks") or []), "Bank consistency checks")
                _show_frame(quality.get("metrics") if isinstance(quality.get("metrics"), pd.DataFrame) else pd.DataFrame([{"Metric": k, "Value": v} for k, v in (quality.get("metrics") or {}).items()]), "Bank operating metrics")
                _show_frame(bank_valuation.get("forecast"), "Bank RIM forecast")
                _show_frame(bank_valuation.get("scenarios"), "Bank scenarios")
                _show_frame(bank_valuation.get("sensitivity"), "Bank sensitivity")
                for note in quality.get("notes") or []:
                    st.warning(note)
            else:
                st.warning((bank_valuation or {}).get("reason", "Bank RIM belum tersedia."))
        else:
            st.info("Modul ini aktif untuk bank. Emiten non-bank menggunakan DCF/FCFE atau metode sektoral yang sesuai.")

    # 10. Scenario Analysis
    with tabs[9]:
        st.subheader("Bear / Base / Bull")
        if is_bank(data):
            scenario_result = None
            st.session_state.pop("equity_scenario_result", None)
            if bank_valuation and bank_valuation.get("available"):
                _show_frame(bank_valuation.get("scenarios"), "Bank RIM scenarios")
                st.caption("Bank scenarios are based on expected ROE, cost of equity, and stable book-value growth.")
            else:
                st.info("Bank RIM scenarios menunggu data book value, ROE, cost of equity dan pertumbuhan yang tervalidasi.")
        else:
            from scenario_ui import render_scenario_analysis
            scenario_result = render_scenario_analysis(data, fx_rate=fx_rate, years=years)
            st.session_state["equity_scenario_result"] = scenario_result
            if scenario_result and scenario_result.get("available"):
                results = scenario_result.get("results") or {}
                rows = []
                for name, item in results.items():
                    rows.append({
                        "Scenario": name,
                        "Status": "Available" if item.get("available") else "Not available",
                        "Intrinsic value / share": item.get("intrinsic_value_per_share"),
                        "Upside / downside (%)": item.get("upside_downside_pct"),
                        "Reason": item.get("reason"),
                    })
                _show_frame(pd.DataFrame(rows), "Scenario comparison")
                st.caption("Skenario merupakan hasil asumsi model, bukan probabilitas atau target harga.")
            else:
                st.warning((scenario_result or {}).get("reason", "Scenario Analysis belum tersedia."))

    # 11. Sensitivity Analysis
    with tabs[10]:
        st.subheader("Sensitivity analysis")
        if is_bank(data) and bank_valuation and bank_valuation.get("available"):
            _show_frame(bank_valuation.get("sensitivity"), "Bank RIM sensitivity · ROE versus cost of equity")
        elif scenario_result and scenario_result.get("sensitivity"):
            sensitivity = scenario_result["sensitivity"]
            st.write("Scenario WACC versus terminal growth")
            scenario_matrix = []
            growth_values = sensitivity.get("terminal_growth_values") or []
            for row in sensitivity.get("sensitivity") or []:
                display_row = {"WACC": row.get("wacc")}
                for index, growth_value in enumerate(growth_values):
                    cell = (row.get("values") or [])[index] if index < len(row.get("values") or []) else {}
                    display_row[f"Terminal growth {growth_value:.1%}"] = cell.get("value_per_share") if cell.get("available") else "N/M"
                scenario_matrix.append(display_row)
            _show_frame(pd.DataFrame(scenario_matrix), "Scenario sensitivity")
            operating = scenario_result.get("operating_sensitivity") or {}
            if operating:
                st.write("Revenue growth versus EBITDA margin")
                st.caption(operating.get("note", ""))
                operating_rows = []
                revenue_growth_values = operating.get("revenue_growth_values") or []
                for row in operating.get("sensitivity") or []:
                    display_row = {"EBITDA margin": row.get("ebitda_margin")}
                    for index, growth_value in enumerate(revenue_growth_values):
                        cell = (row.get("values") or [])[index] if index < len(row.get("values") or []) else {}
                        display_row[f"Revenue growth {growth_value:.1%}"] = cell.get("value_per_share") if cell.get("available") else "N/M"
                    operating_rows.append(display_row)
                _show_frame(pd.DataFrame(operating_rows), "Operating sensitivity")
        elif dcf and dcf.get("available"):
            sensitivity = dcf_sensitivity(
                data,
                growth_rates=[0.00, 0.05, 0.10],
                wacc_rates=[0.10, 0.12, 0.14],
                years=years,
                terminal_growth=(dcf.get("assumptions") or {}).get("terminal_growth", 0.025),
                fx_rate=fx_rate,
                cash_flow_method=dcf.get("cash_flow_method", "auto"),
                cost_of_equity=dcf.get("discount_rate"),
            )
            if sensitivity.get("available"):
                _show_frame(sensitivity.get("matrix"), "DCF sensitivity matrix")
                st.caption(sensitivity.get("warning", ""))
            else:
                st.warning(sensitivity.get("reason", "Sensitivity unavailable."))
        else:
            st.info("Sensitivity menunggu hasil DCF atau Scenario Analysis.")

    # 12. Risk Assessment
    with tabs[11]:
        st.subheader("Risk assessment")
        close = None
        if isinstance(history, pd.DataFrame) and "Close" in history.columns:
            close = pd.to_numeric(history["Close"], errors="coerce").dropna()
        if close is not None and len(close) > 1:
            returns = close.pct_change().dropna()
            drawdown = close / close.cummax() - 1
            var_95 = float(returns.quantile(0.05) * 100)
            expected_shortfall_95 = float(returns[returns <= returns.quantile(0.05)].mean() * 100)
            volume = pd.to_numeric(history["Volume"], errors="coerce") if "Volume" in history.columns else pd.Series(dtype=float)
            traded_value = close * volume if not volume.empty else pd.Series(dtype=float)
            average_daily_value_20d = float(traded_value.tail(20).mean()) if not traded_value.empty else None
            risk_rows = [
                {"Metric": "Annualized volatility (%)", "Value": data.get("annualized_volatility_pct")},
                {"Metric": "Maximum historical drawdown (%)", "Value": float(drawdown.min() * 100)},
                {"Metric": "Historical 1-day VaR 95 (%)", "Value": var_95},
                {"Metric": "Historical 1-day expected shortfall 95 (%)", "Value": expected_shortfall_95},
                {"Metric": "Worst daily return (%)", "Value": float(returns.min() * 100)},
                {"Metric": "Best daily return (%)", "Value": float(returns.max() * 100)},
                {"Metric": "Average daily traded value · last 20 bars", "Value": average_daily_value_20d},
                {"Metric": "Net debt / EBITDA", "Value": ((_ratio(ratios, "Total debt") - _ratio(ratios, "Cash and equivalents")) / _ratio(ratios, "EBITDA")) if _ratio(ratios, "Total debt") is not None and _ratio(ratios, "Cash and equivalents") is not None and _ratio(ratios, "EBITDA") not in (None, 0) else None},
            ]
            _show_frame(pd.DataFrame(risk_rows), "Risk metrics")
            st.warning("Risiko historis bukan estimasi kerugian maksimum. Beta, liquidity-at-risk, stress testing, and sector risk need separate validated data.")
        else:
            st.info("Data historis belum cukup untuk menghitung drawdown dan return risk.")

    # 13. Investment Thesis
    with tabs[12]:
        st.subheader("Investment thesis workspace")
        st.caption("Catatan analis bersifat manual. Sistem tidak mengarang katalis atau peristiwa korporasi.")
        owner_for_picker = str(st.session_state.get("_auth_subject_id") or "").strip()
        thesis_id_key = f"equity_hub_thesis_id_{ticker}"
        try:
            from thesis_store import list_theses, get_thesis
            from security_controls import require_permission
            require_permission(st.session_state.get("_auth_role"), "manage_thesis")
            available_theses = [
                item for item in list_theses(owner_for_picker)
                if str(item.get("ticker", "")).upper() == ticker.upper()
            ] if owner_for_picker else []
            if available_theses:
                thesis_options = {
                    f"{item.get('title')} · v{item.get('current_version')} · {item.get('status')}": item.get("id")
                    for item in available_theses
                }
                current_id = st.session_state.get(thesis_id_key)
                labels = list(thesis_options)
                default_index = next(
                    (i for i, label in enumerate(labels) if thesis_options[label] == current_id),
                    0,
                )
                selected_thesis_label = st.selectbox(
                    "Load an existing saved thesis",
                    labels,
                    index=default_index,
                    key=f"existing_thesis_picker_{ticker}",
                )
                if st.button("Load selected thesis version", key=f"load_thesis_{ticker}"):
                    selected_id = thesis_options[selected_thesis_label]
                    loaded = get_thesis(owner_for_picker, selected_id)
                    payload = loaded.get("content") or {}
                    st.session_state[thesis_id_key] = selected_id
                    st.session_state[f"thesis_title_{ticker}"] = loaded.get("title") or f"{ticker} Investment Thesis"
                    st.session_state[f"thesis_body_{ticker}"] = payload.get("base_case", "")
                    st.session_state[f"thesis_bull_{ticker}"] = payload.get("bull_case", "")
                    st.session_state[f"thesis_bear_{ticker}"] = payload.get("bear_case", "")
                    st.session_state[f"thesis_catalysts_{ticker}"] = "\n".join(payload.get("catalysts") or [])
                    st.session_state[f"thesis_risks_{ticker}"] = "\n".join(payload.get("risks") or [])
                    st.session_state[f"thesis_invalidation_{ticker}"] = payload.get("invalidation", "")
                    st.session_state[f"thesis_horizon_{ticker}"] = payload.get("investment_horizon", "12 months")
                    st.session_state[f"thesis_stance_{ticker}"] = payload.get("analyst_stance", "Not rated")
                    st.session_state[f"thesis_status_{ticker}"] = loaded.get("status", "DRAFT")
                    st.session_state[f"thesis_review_date_{ticker}"] = loaded.get("review_date", "")
                    st.session_state[f"saved_thesis_{ticker}"] = {
                        "id": selected_id, "title": loaded.get("title"), **payload,
                        "status": loaded.get("status"), "review_date": loaded.get("review_date"),
                    }
                    st.rerun()
            else:
                st.caption("No saved thesis exists for this ticker yet.")
        except Exception as thesis_load_error:
            st.caption(f"Saved thesis list is unavailable for this role or storage configuration ({type(thesis_load_error).__name__}).")
        thesis_title = st.text_input("Thesis title", value=f"{ticker} Investment Thesis", key=f"thesis_title_{ticker}")
        thesis = st.text_area("Investment thesis / base case", key=f"thesis_body_{ticker}", height=120)
        bull_case = st.text_area("Bull case", key=f"thesis_bull_{ticker}")
        bear_case = st.text_area("Bear case", key=f"thesis_bear_{ticker}")
        catalysts = st.text_area("Key catalysts · include date and source", key=f"thesis_catalysts_{ticker}")
        risks = st.text_area("Key risks · include date and source", key=f"thesis_risks_{ticker}")
        invalidation = st.text_area("Thesis invalidation criteria", key=f"thesis_invalidation_{ticker}")
        horizon = st.selectbox("Investment horizon", ["Short term", "12 months", "3 years", "5 years"], key=f"thesis_horizon_{ticker}")
        stance = st.selectbox("Analyst stance", ["Not rated", "Positive", "Neutral", "Negative"], key=f"thesis_stance_{ticker}")
        status = st.selectbox("Thesis status", ["DRAFT", "ACTIVE", "WATCH", "CLOSED"], key=f"thesis_status_{ticker}")
        review_date = st.text_input("Review date (YYYY-MM-DD)", key=f"thesis_review_date_{ticker}")
        if st.button("Save versioned thesis", key=f"save_thesis_{ticker}"):
            try:
                from thesis_store import create_thesis, update_thesis
                from security_controls import require_permission, record_audit_event
                owner = str(st.session_state.get("_auth_subject_id") or "").strip()
                actor = owner
                require_permission(st.session_state.get("_auth_role"), "manage_thesis")
                if not owner:
                    raise PermissionError("Authenticated owner identity is unavailable.")
                content = {
                    "base_case": thesis,
                    "bull_case": bull_case,
                    "bear_case": bear_case,
                    "catalysts": [line.strip() for line in catalysts.splitlines() if line.strip()],
                    "risks": [line.strip() for line in risks.splitlines() if line.strip()],
                    "invalidation": invalidation,
                    "investment_horizon": horizon,
                    "analyst_stance": stance,
                    "source_data": {
                        "provider": data.get("data_source"),
                        "price_date": data.get("latest_price_date"),
                        "financial_period": data.get("latest_financial_period"),
                        "currency": data.get("currency"),
                    },
                }
                saved_id_key = f"equity_hub_thesis_id_{ticker}"
                saved_id = st.session_state.get(saved_id_key)
                if saved_id:
                    version = update_thesis(
                        owner, saved_id, title=thesis_title, content=content,
                        status=status, review_date=review_date, actor_id=actor,
                    )
                    action, audit_id = "THESIS_VERSION_UPDATE", saved_id
                    st.success(f"Versi tesis {version} tersimpan di thesis store.")
                else:
                    saved_id = create_thesis(
                        owner, ticker, str(data.get("market") or "IDX"),
                        thesis_title, content, status=status,
                        review_date=review_date, actor_id=actor,
                    )
                    st.session_state[saved_id_key] = saved_id
                    action, audit_id = "THESIS_CREATE", saved_id
                    st.success("Investment thesis tersimpan di owner-scoped thesis store.")
                try:
                    record_audit_event(
                        owner, st.session_state.get("_auth_role"), action,
                        "research_thesis", audit_id,
                        details={"ticker": ticker, "status": status},
                    )
                except Exception:
                    st.warning("Tesis tersimpan, tetapi audit event tidak berhasil dicatat.")
                st.session_state[f"saved_thesis_{ticker}"] = {
                    "id": saved_id, "title": thesis_title, **content,
                    "status": status, "review_date": review_date,
                }
            except Exception as exc:
                st.error(f"Tesis tidak dapat disimpan ({type(exc).__name__}): {exc}")
        saved = st.session_state.get(f"saved_thesis_{ticker}")
        if saved:
            st.caption(f"Thesis ID: {saved.get('id')} · Status: {saved.get('status')} · Review: {saved.get('review_date') or 'Not scheduled'}")

    # 14. Research Report
    with tabs[13]:
        st.subheader("Research report export")
        st.caption("Ekspor menggunakan snapshot data, hasil valuasi, scenario, dan bank model yang tersedia saat ini.")
        saved_thesis = st.session_state.get(f"saved_thesis_{ticker}")
        research_context = {}
        if isinstance(peer_frame, pd.DataFrame) and not peer_frame.empty:
            research_context["Comparable Valuation"] = peer_frame
        if isinstance(history, pd.DataFrame) and not history.empty:
            technical_frame = history.copy()
            if "Date" in technical_frame.columns:
                technical_frame = technical_frame.set_index(pd.to_datetime(technical_frame["Date"], errors="coerce"))
                technical_frame = technical_frame.drop(columns=["Date"], errors="ignore")
            technical_latest = add_indicators(technical_frame).iloc[-1]
            research_context["Technical Indicators"] = {
                key: technical_latest.get(key)
                for key in ("RSI14", "SMA20", "SMA50", "SMA200", "EMA9", "EMA21", "EMA55", "MACD", "MACD_SIGNAL", "ATR14")
                if key in technical_latest.index
            }
            close_series = pd.to_numeric(history["Close"], errors="coerce").dropna()
            if len(close_series) > 1:
                return_series = close_series.pct_change().dropna()
                drawdown_series = close_series / close_series.cummax() - 1
                research_context["Risk Assessment"] = {
                    "Annualized volatility (%)": data.get("annualized_volatility_pct"),
                    "Maximum drawdown (%)": float(drawdown_series.min() * 100),
                    "Historical VaR 95 (%)": float(return_series.quantile(0.05) * 100),
                    "Expected shortfall 95 (%)": float(return_series[return_series <= return_series.quantile(0.05)].mean() * 100),
                }
        excel_bytes = make_excel_report(
            data, dcf, multistage_dcf=multistage_dcf,
            scenario_result=scenario_result, bank_valuation=bank_valuation,
            research_thesis=saved_thesis, research_context=research_context,
        )
        pdf_bytes = make_pdf_report(
            data, dcf, multistage_dcf=multistage_dcf,
            scenario_result=scenario_result, bank_valuation=bank_valuation,
            research_thesis=saved_thesis, research_context=research_context,
        )
        col1, col2 = st.columns(2)
        col1.download_button(
            "Download Excel research report", excel_bytes,
            file_name=f"{ticker.replace('.', '_')}_integrated_research.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"hub_excel_{ticker}",
        )
        col2.download_button(
            "Download PDF research report", pdf_bytes,
            file_name=f"{ticker.replace('.', '_')}_integrated_research.pdf",
            mime="application/pdf",
            key=f"hub_pdf_{ticker}",
        )
