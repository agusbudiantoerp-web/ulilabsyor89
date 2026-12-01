import pandas as pd
import streamlit as st

from scenario_engine import run_scenarios, scenario_sensitivity, operating_scenario_sensitivity


def render_scenario_analysis(data: dict, fx_rate: float, years: int = 5):
    st.subheader("Scenario Analysis")
    st.caption("Bear, Base, and Bull valuation based on explicit operating assumptions.")

    st.caption("Catatan katalis dan risiko diisi analis; sistem tidak mengarang peristiwa korporasi.")
    catalyst_notes = st.text_area(
        "Katalis utama (opsional, sertakan tanggal/sumber bila tersedia)",
        value="", key=f"scenario_catalysts_{data.get('ticker', 'unknown')}",
        help="Contoh: ekspansi kapasitas, kontrak baru, perubahan regulasi. Cantumkan sumber dan tanggal."
    )
    risk_notes = st.text_area(
        "Risiko utama (opsional, sertakan tanggal/sumber bila tersedia)",
        value="", key=f"scenario_risks_{data.get('ticker', 'unknown')}",
        help="Contoh: leverage, volatilitas bahan baku, risiko proyek, likuiditas."
    )

    ratios = data.get("ratios", {})

    revenue = ratios.get("Revenue")
    total_debt = ratios.get("Total debt")
    cash = ratios.get("Cash and equivalents")
    shares = ratios.get("Shares outstanding")
    current_price = data.get("price")

    required_values = {
        "Revenue": revenue,
        "Total debt": total_debt,
        "Cash and equivalents": cash,
        "Shares outstanding": shares,
        "Current price": current_price,
    }

    missing = [name for name, value in required_values.items() if value is None]

    if missing:
        reason = "Data belum lengkap: " + ", ".join(missing)
        st.warning("Scenario Analysis tidak tersedia. " + reason)
        return {"available": False, "reason": reason}

    financial_currency = data.get("financial_currency") or data.get("currency")
    quote_currency = data.get("quote_currency") or data.get("currency")

    if financial_currency != quote_currency:
        try:
            effective_fx = float(fx_rate)
        except (TypeError, ValueError):
            reason = (
                f"FX rate wajib diisi untuk konversi {financial_currency} ke {quote_currency}."
            )
            st.warning("Scenario Analysis tidak tersedia. " + reason)
            return {"available": False, "reason": reason, "ticker": data.get("ticker")}
        if not pd.notna(effective_fx) or effective_fx <= 0:
            reason = "FX rate harus berupa angka positif."
            st.warning("Scenario Analysis tidak tersedia. " + reason)
            return {"available": False, "reason": reason, "ticker": data.get("ticker")}
    else:
        effective_fx = 1.0

    net_debt = float(total_debt) - float(cash)

    financials = {
        "ticker": data.get("ticker", "Unknown"),
        "revenue_base": float(revenue),
        "net_debt": net_debt,
        "shares_outstanding": float(shares),
        "current_price": float(current_price),
        "fx_rate": effective_fx,
        "financial_currency": financial_currency,
        "quote_currency": quote_currency,
    }

    st.caption(
        f"Financial currency: {financial_currency} | "
        f"Share currency: {quote_currency} | "
        f"FX conversion: {effective_fx:,.2f}"
    )

    st.write("**Financial inputs used by the scenario model**")

    input_table = pd.DataFrame([
        {"Input": "Revenue", "Value": revenue, "Currency": financial_currency},
        {"Input": "Total debt", "Value": total_debt, "Currency": financial_currency},
        {"Input": "Cash", "Value": cash, "Currency": financial_currency},
        {"Input": "Net debt", "Value": net_debt, "Currency": financial_currency},
        {"Input": "Shares outstanding", "Value": shares, "Currency": "Shares"},
        {"Input": "Current share price", "Value": current_price, "Currency": quote_currency},
    ])

    st.dataframe(input_table, use_container_width=True, hide_index=True)

    def _scenario_number(value, default=None):
        try:
            number = float(value)
            return number if pd.notna(number) and abs(number) != float("inf") else default
        except (TypeError, ValueError):
            return default

    revenue_value = _scenario_number(revenue)
    reported_ebitda = _scenario_number(ratios.get("Normalized EBITDA"), _scenario_number(ratios.get("EBITDA")))
    da_value = _scenario_number(ratios.get("Depreciation and amortization"))
    capex_value = _scenario_number(ratios.get("Capital expenditure"))
    ar_value = _scenario_number(ratios.get("Accounts receivable"))
    inventory_value = _scenario_number(ratios.get("Inventory"))
    ap_value = _scenario_number(ratios.get("Accounts payable"))
    base_margin = (
        min(1.0, max(0.0, reported_ebitda / revenue_value))
        if revenue_value is not None and revenue_value > 0 and reported_ebitda is not None
        else 0.12
    )
    base_da_pct = (
        min(1.0, max(0.0, da_value / revenue_value))
        if revenue_value is not None and revenue_value > 0 and da_value is not None
        else 0.0305
    )
    base_capex_pct = (
        min(2.0, max(0.0, abs(capex_value) / revenue_value))
        if revenue_value is not None and revenue_value > 0 and capex_value is not None
        else 0.094
    )
    base_nwc_pct = (
        (ar_value + inventory_value - ap_value) / revenue_value
        if revenue_value is not None and revenue_value > 0
        and ar_value is not None and inventory_value is not None and ap_value is not None
        else 0.0
    )
    base_tax_rate = _scenario_number(ratios.get("Tax Rate For Calcs"))
    if base_tax_rate is None or not 0 <= base_tax_rate <= 1:
        pretax = _scenario_number(ratios.get("Pretax income"))
        tax = _scenario_number(ratios.get("Tax provision"))
        base_tax_rate = tax / pretax if pretax is not None and pretax > 0 and tax is not None and 0 <= tax / pretax <= 1 else 0.22

    scenario_defaults = {
        "Bear": {
            "revenue_growth": 0.02, "ebitda_margin": max(0.0, base_margin - 0.03),
            "da_pct_revenue": base_da_pct, "capex_pct_revenue": min(2.0, base_capex_pct * 1.10),
            "nwc_pct_revenue": base_nwc_pct, "tax_rate": base_tax_rate,
            "wacc": 0.15, "terminal_growth": 0.02,
        },
        "Base": {
            "revenue_growth": 0.05, "ebitda_margin": base_margin,
            "da_pct_revenue": base_da_pct, "capex_pct_revenue": base_capex_pct,
            "nwc_pct_revenue": base_nwc_pct, "tax_rate": base_tax_rate,
            "wacc": 0.12, "terminal_growth": 0.025,
        },
        "Bull": {
            "revenue_growth": 0.10, "ebitda_margin": min(1.0, base_margin + 0.03),
            "da_pct_revenue": base_da_pct, "capex_pct_revenue": max(0.0, base_capex_pct * 0.90),
            "nwc_pct_revenue": base_nwc_pct, "tax_rate": base_tax_rate,
            "wacc": 0.10, "terminal_growth": 0.03,
        },
    }
    display_names = {
        "revenue_growth": "Revenue growth (%)",
        "ebitda_margin": "EBITDA margin (%)",
        "da_pct_revenue": "D&A / Revenue (%)",
        "capex_pct_revenue": "CAPEX / Revenue (%)",
        "nwc_pct_revenue": "NWC / Revenue (%)",
        "tax_rate": "Tax rate (%)",
        "wacc": "WACC (%)",
        "terminal_growth": "Terminal growth (%)",
    }
    editable = pd.DataFrame.from_dict(scenario_defaults, orient="index")
    editable.index.name = "Scenario"
    editable = editable.rename(columns=display_names) * 100
    st.markdown("#### Editable Bear / Base / Bull assumptions")
    st.caption("Semua nilai pada tabel dalam persen. Perubahan dihitung ulang pada seluruh forecast dan sensitivity.")
    with st.expander("Edit operating and discount-rate assumptions", expanded=True):
        edited = st.data_editor(
            editable,
            key=f"scenario_assumptions_{data.get('ticker', 'unknown')}",
            use_container_width=True,
            num_rows="fixed",
        )
    scenarios = {}
    for scenario_name, row in edited.iterrows():
        values = {}
        for field, label in display_names.items():
            value = pd.to_numeric(row.get(label), errors="coerce")
            if pd.isna(value):
                st.error(f"Asumsi {scenario_name} · {label} harus berupa angka.")
                return {"available": False, "reason": f"Invalid scenario input: {scenario_name} / {label}"}
            values[field] = float(value) / 100
        scenarios[str(scenario_name)] = values

    results = run_scenarios(financials, scenarios, years=years)
    rows = []

    for name, result in results["scenarios"].items():
        if result.get("available"):
            rows.append({
                "Scenario": name,
                "Status": "Available",
                "Intrinsic value / share": result["intrinsic_value_per_share"],
                "Upside / Downside (%)": result["upside_downside_pct"],
                "Enterprise value": result["enterprise_value"],
                "Equity value": result["equity_value"],
                "Reason": "",
            })
        else:
            rows.append({
                "Scenario": name,
                "Status": "Not available",
                "Intrinsic value / share": None,
                "Upside / Downside (%)": None,
                "Enterprise value": result.get("enterprise_value"),
                "Equity value": result.get("equity_value"),
                "Reason": result.get("reason", "Not available"),
            })

    st.subheader("Bear / Base / Bull comparison")
    st.caption("Valuation figures use the share's quote currency: " + str(quote_currency))
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    for name, result in results["scenarios"].items():
        with st.expander(f"{name} scenario assumptions and forecast"):
            st.json(scenarios[name])

            if result.get("forecast"):
                st.dataframe(
                    pd.DataFrame(result["forecast"]),
                    use_container_width=True,
                    hide_index=True,
                )

            if not result.get("available"):
                st.warning(result.get("reason", "Scenario valuation unavailable."))
            for warning in result.get("model_warnings") or []:
                st.warning(warning)

    st.subheader("DCF Sensitivity Analysis")

    selected_scenario = st.selectbox(
        "Sensitivity assumptions",
        ["Base", "Bull", "Bear"],
        index=1,
        key="scenario_sensitivity_case",
    )

    sensitivity = scenario_sensitivity(
        financials,
        scenarios[selected_scenario],
        years=years,
    )

    if sensitivity.get("available"):
        growth_values = sensitivity["terminal_growth_values"]
        table_rows = []

        for row in sensitivity["sensitivity"]:
            item = {"WACC": f"{row['wacc']:.1%}"}

            for index, growth in enumerate(growth_values):
                cell = row["values"][index]

                if cell.get("available"):
                    display_value = (
                        f"{cell['value_per_share']:,.2f} {quote_currency}"
                    )
                else:
                    equity = cell.get("equity_value")
                    if equity is not None:
                        display_value = (
                            f"N/M | Equity: {equity:,.0f} "
                            f"{financial_currency}"
                        )
                    else:
                        display_value = "N/M"

                item[f"Terminal growth {growth:.1%}"] = display_value

            table_rows.append(item)

        st.dataframe(
            pd.DataFrame(table_rows),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(sensitivity["note"])
    else:
        st.info("Sensitivity analysis is not available.")

    st.subheader("Operating Assumption Sensitivity")
    st.caption(
        "Matriks ini menghitung ulang seluruh proyeksi FCFF untuk kombinasi "
        "pertumbuhan pendapatan dan margin EBITDA. Angka bukan probabilitas atau target harga."
    )
    try:
        growth_axis = [
            max(-1.0, scenarios[selected_scenario]["revenue_growth"] + delta)
            for delta in (-0.05, -0.025, 0.0, 0.025, 0.05)
        ]
        margin_axis = [
            min(1.0, max(-1.0, scenarios[selected_scenario]["ebitda_margin"] + delta))
            for delta in (-0.05, -0.025, 0.0, 0.025, 0.05)
        ]
        growth_axis = list(dict.fromkeys(growth_axis))
        margin_axis = list(dict.fromkeys(margin_axis))
        operating_sensitivity = operating_scenario_sensitivity(
            financials, scenarios[selected_scenario],
            revenue_growth_values=growth_axis,
            ebitda_margin_values=margin_axis,
            years=years,
        )
        matrix_rows = []
        for matrix_row in operating_sensitivity["sensitivity"]:
            display_row = {"EBITDA margin": f"{matrix_row['ebitda_margin']:.1%}"}
            for index, growth in enumerate(growth_axis):
                cell = matrix_row["values"][index]
                display_row[f"Revenue growth {growth:.1%}"] = (
                    f"{cell['value_per_share']:,.2f} {quote_currency}"
                    if cell["available"] else "N/M"
                )
            matrix_rows.append(display_row)
        st.dataframe(pd.DataFrame(matrix_rows), use_container_width=True, hide_index=True)
        st.caption(operating_sensitivity["note"])
    except Exception as exc:
        operating_sensitivity = {"available": False, "reason": str(exc)}
        st.warning("Operating sensitivity tidak tersedia: " + str(exc))

    st.warning(
        "Scenario results depend on assumptions, not guaranteed future prices. "
        "Review financial data and assumptions before using these results."
    )
    return {
        "available": True,
        "ticker": financials.get("ticker"),
        "financials": financials,
        "assumptions": scenarios,
        "results": results.get("scenarios", {}),
        "sensitivity": sensitivity,
        "operating_sensitivity": operating_sensitivity,
        "selected_scenario": selected_scenario,
        "research_context": {
            "catalysts": catalyst_notes.strip(),
            "risks": risk_notes.strip(),
            "analyst_note": "Katalis dan risiko merupakan catatan analis yang dimasukkan manual; bukan hasil verifikasi otomatis.",
        },
        "source_metadata": {
            "provider": data.get("data_source", "Yahoo Finance"),
            "generated_at_utc": data.get("as_of"),
            "latest_price_date": data.get("latest_price_date"),
            "income_statement_period": data.get("latest_financial_period"),
            "balance_sheet_period": data.get("latest_balance_period"),
            "cash_flow_period": data.get("latest_cashflow_period"),
            "financial_currency": financial_currency,
            "quote_currency": quote_currency,
            "fx_rate": effective_fx,
        },
    }
