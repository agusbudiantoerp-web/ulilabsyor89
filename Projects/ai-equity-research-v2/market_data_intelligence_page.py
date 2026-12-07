"""Market intelligence hub for full universes and provenance-aware flow imports."""
from __future__ import annotations
import pandas as pd
import streamlit as st
from ui_theme import render_page_hero
from security_controls import require_permission
from market_universe_registry import parse_idx_listed_equities,parse_nasdaq_directory,combine_universes
from broker_flow_adapter import normalize_flow_csv
from report_export_utils import safe_csv_bytes
from cross_source_validation import normalize_alternate_ohlcv, compare_close_series
from market_data_provider import YahooFinanceProvider
from market_engine import resolve_market_ticker

def render_market_data_intelligence() -> None:
    require_permission(st.session_state.get("_auth_role"),"run_analysis")
    render_page_hero("MARKET REFERENCE DATA", "Universe & Institutional Flow Intelligence", "Import full exchange listing files and normalized broker/foreign-flow feeds with explicit source classification.", "IDX / US UNIVERSE  ·  BROKER FLOW  ·  FOREIGN FLOW")
    st.warning("Sumber yang belum tersedia atau belum memiliki lisensi tidak akan diganti data simulasi. File yang diimpor hanya aktif pada sesi workspace ini.")
    tab_universe,tab_broker,tab_foreign,tab_cross=st.tabs(["Full Market Universe","Broker Intelligence","Foreign Flow","Cross-Source Validation"])
    with tab_universe:
        st.subheader("IDX — Daftar Saham BEI")
        st.caption("Unduh daftar saham dari halaman resmi BEI, lalu unggah file CSV/XLSX yang memuat kolom Kode. Halaman resmi menampilkan lebih dari 900 saham; jumlah berubah mengikuti pencatatan/delisting.")
        st.link_button("Buka Daftar Saham BEI","https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham")
        idx_file=st.file_uploader("IDX official listing CSV/XLSX",type=["csv","xlsx"],key="full_idx_file")
        st.divider()
        st.subheader("US — Nasdaq and Other Exchange Listings")
        st.caption("Unggah dua file resmi nasdaqlisted.txt dan otherlisted.txt. Nasdaq menyatakan symbol directory diperbarui berkala. Patuhi ketentuan penggunaan Nasdaq; sumber ini dibatasi untuk penggunaan personal/non-komersial tanpa izin tambahan.")
        st.link_button("Nasdaq Symbol Directory definitions","https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs")
        a,b=st.columns(2)
        nasdaq_file=a.file_uploader("nasdaqlisted.txt",type=["txt"],key="nasdaq_listed_file")
        other_file=b.file_uploader("otherlisted.txt",type=["txt"],key="nasdaq_other_file")
        if st.button("Validate & load exchange universe",type="primary",key="load_exchange_universe"):
            try:
                frames=[]; meta={}
                if idx_file is not None:
                    idx,meta_idx=parse_idx_listed_equities(idx_file);frames.append(idx);meta["IDX"]=meta_idx
                if nasdaq_file is not None and other_file is not None:
                    us,meta_us=parse_nasdaq_directory(nasdaq_file,other_file);frames.append(us);meta["US"]=meta_us
                elif nasdaq_file is not None or other_file is not None:
                    raise ValueError("Untuk US, unggah kedua file: nasdaqlisted.txt dan otherlisted.txt.")
                if not frames: raise ValueError("Unggah minimal file daftar saham IDX atau kedua file US.")
                combined=combine_universes(*frames)
                st.session_state["exchange_universe"]=combined
                st.session_state["exchange_universe_meta"]=meta
                st.success(f"Universe berhasil dimuat: {len(combined):,} instrumen.")
            except Exception as exc: st.error(f"Universe tidak dimuat: {type(exc).__name__}: {exc}")
        universe=st.session_state.get("exchange_universe")
        if isinstance(universe,pd.DataFrame) and not universe.empty:
            meta=st.session_state.get("exchange_universe_meta",{})
            for market,group in universe.groupby("market"):
                st.metric(f"{market} universe",f"{len(group):,} symbols")
                st.caption(f"Source metadata: {meta.get(market,{})}")
            st.dataframe(universe,use_container_width=True,hide_index=True)
            st.download_button("Download loaded universe CSV",safe_csv_bytes(universe),"equity_research_exchange_universe.csv","text/csv")
            st.caption("US directory excludes test issues and ETFs. Warrants, rights and units remain in the reference registry but are marked research_eligible=False; Advanced Screener uses only research-eligible shares by default.")
    with tab_broker:
        st.subheader("Broker Intelligence — Quant Terminal / Broker Export")
        st.caption("Upload broker summary CSV exported from an authorized feed or Quant Terminal. Required fields: date, ticker, broker, and net value or buy/sell values. Manual CSV/official file is not a continuous live feed.")
        upload=st.file_uploader("Broker flow CSV",type=["csv"],key="broker_flow_file")
        source=st.text_input("Broker data provider / source",key="broker_flow_source")
        source_url=st.text_input("Source URL (optional)",key="broker_flow_url")
        classification=st.selectbox("Data classification",["OFFICIAL_FILE","MANUAL_CSV","SIMULATED"],index=2,key="broker_flow_class")
        if st.button("Validate broker flow CSV",key="validate_broker_flow"):
            try:
                result=normalize_flow_csv(upload,source_name=source or "User uploaded broker feed",source_url=source_url,data_class=classification,flow_type="BROKER")
                st.session_state["broker_flow_import"]=result
                if not result["research_eligible"]: st.warning("Data SIMULATED: dilarang ditampilkan sebagai data broker aktual.")
                elif result["data_class"] != "LIVE_API": st.info("File ini bukan continuous live API feed; perhatikan retrieved_at dan periode datanya.")
                else: st.success(f"{len(result['records'])} broker-flow records valid; classification: {result['data_class']}.")
            except Exception as exc: st.error(f"Broker flow rejected: {type(exc).__name__}: {exc}")
        result=st.session_state.get("broker_flow_import")
        if result:
            st.caption(f"Classification: {result['data_class']} · Source: {result['source']} · SHA-256: {result['sha256']}")
            st.dataframe(result["records"],use_container_width=True,hide_index=True)
            if result["research_eligible"]: st.download_button("Download normalized broker flow",safe_csv_bytes(result["records"]),"broker_flow_normalized.csv","text/csv")
            else: st.error("Simulated data excluded from live/research export.")
    with tab_foreign:
        st.subheader("Foreign Flow — Official / Licensed Feed")
        st.caption("Format minimum: date, ticker, foreign buy and foreign sell; atau date, ticker, net value. Data foreign flow IDX juga dapat diekspor dari Stock Summary BEI bila kolom Foreign Buy/Sell tersedia.")
        st.link_button("IDX Stock Summary","https://www.idx.co.id/en/market-data/trading-summary/stock-summary")
        upload=st.file_uploader("Foreign flow CSV",type=["csv"],key="foreign_flow_file")
        source=st.text_input("Foreign flow provider / source",key="foreign_flow_source")
        source_url=st.text_input("Source URL (optional)",key="foreign_flow_url")
        classification=st.selectbox("Data classification",["OFFICIAL_FILE","MANUAL_CSV","SIMULATED"],index=0,key="foreign_flow_class")
        if st.button("Validate foreign flow CSV",key="validate_foreign_flow"):
            try:
                result=normalize_flow_csv(upload,source_name=source or "User uploaded foreign-flow feed",source_url=source_url,data_class=classification,flow_type="FOREIGN")
                st.session_state["foreign_flow_import"]=result
                if not result["research_eligible"]: st.warning("Data SIMULATED: tidak dianggap foreign flow aktual.")
                else: st.success(f"{len(result['records'])} foreign-flow records valid; classification: {result['data_class']}.")
            except Exception as exc: st.error(f"Foreign flow rejected: {type(exc).__name__}: {exc}")
        result=st.session_state.get("foreign_flow_import")
        if result:
            st.caption(f"Classification: {result['data_class']} · Source: {result['source']} · SHA-256: {result['sha256']}")
            st.dataframe(result["records"],use_container_width=True,hide_index=True)
            if result["research_eligible"]: st.download_button("Download normalized foreign flow",safe_csv_bytes(result["records"]),"foreign_flow_normalized.csv","text/csv")
            else: st.error("Simulated data excluded from live/research export.")

    with tab_cross:
        st.subheader("Cross-Source Price Validation")
        st.caption("Compare uploaded licensed/official OHLCV data against Yahoo Finance. This is a discrepancy check, not proof that either provider is correct.")
        c1,c2,c3=st.columns(3)
        market=c1.selectbox("Market for cross-check",["IDX","US"],key="cross_market")
        ticker=c2.text_input("Ticker for cross-check","BBCA" if market=="IDX" else "AAPL",key="cross_ticker").strip().upper()
        period=c3.selectbox("Yahoo history period",["6mo","1y","2y","5y"],index=1,key="cross_period")
        alternate=st.file_uploader("Alternate provider OHLCV CSV (date, close required)",type=["csv"],key="cross_alternate_file")
        tolerance=st.number_input("Flag discrepancy above (%)",min_value=0.0,max_value=25.0,value=1.0,step=0.25,key="cross_tolerance")
        if st.button("Compare sources",key="run_cross_source_check"):
            try:
                if alternate is None: raise ValueError("Upload alternate provider CSV first.")
                alt,alt_meta=normalize_alternate_ohlcv(alternate)
                resolved=resolve_market_ticker(ticker,market)
                with st.spinner("Fetching Yahoo Finance reference history..."):
                    yahoo=YahooFinanceProvider(cache_ttl_seconds=300).fetch_history(resolved["ticker"],period=period,interval="1d",auto_adjust=True)
                if isinstance(yahoo.columns,pd.MultiIndex): yahoo.columns=yahoo.columns.get_level_values(0)
                comparison=compare_close_series(yahoo["Close"],alt["close"],tolerance_pct=tolerance)
                st.session_state["cross_source_result"]={"comparison":comparison,"alternate_meta":alt_meta,"ticker":resolved["ticker"],"market":market}
            except Exception as exc:
                st.error(f"Cross-source validation failed: {type(exc).__name__}: {exc}")
        cross_result=st.session_state.get("cross_source_result") or {}
        if cross_result:
            comparison=cross_result["comparison"]
            st.caption(f"{cross_result['ticker']} · Yahoo Finance vs uploaded source · alternate SHA-256: {cross_result['alternate_meta']['sha256']}")
            if comparison.get("available"):
                a,b,d=st.columns(3)
                a.metric("Matched dates",comparison["matched_dates"])
                b.metric("Flagged dates",comparison["flagged_dates"])
                d.metric("Maximum absolute difference",f"{comparison['max_abs_difference_pct']:.2f}%")
                st.dataframe(comparison["comparison"],use_container_width=True,hide_index=True)
                st.warning("Selisih harga dapat berasal dari corporate-action adjustment, timezone, currency, atau metodologi provider. Jangan menggabungkan data sebelum basis harga disamakan.")
            else:
                st.warning(comparison.get("reason","No overlapping observations."))
