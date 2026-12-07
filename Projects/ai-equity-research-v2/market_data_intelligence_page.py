"""Market intelligence hub for full universes and provenance-aware flow imports."""
from __future__ import annotations
import pandas as pd
import streamlit as st
from ui_theme import render_page_hero
from security_controls import require_permission
from market_universe_registry import parse_idx_listed_equities,parse_nasdaq_directory,combine_universes
from broker_flow_adapter import normalize_flow_csv
from report_export_utils import safe_csv_bytes

def render_market_data_intelligence() -> None:
    require_permission(st.session_state.get("_auth_role"),"run_analysis")
    render_page_hero("MARKET REFERENCE DATA", "Universe & Institutional Flow Intelligence", "Import full exchange listing files and normalized broker/foreign-flow feeds with explicit source classification.", "IDX / US UNIVERSE  ·  BROKER FLOW  ·  FOREIGN FLOW")
    st.warning("Sumber yang belum tersedia atau belum memiliki lisensi tidak akan diganti data simulasi. File yang diimpor hanya aktif pada sesi workspace ini.")
    tab_universe,tab_broker,tab_foreign=st.tabs(["Full Market Universe","Broker Intelligence","Foreign Flow"])
    with tab_universe:
        st.subheader("IDX — Daftar Saham BEI")
        st.caption("Unduh daftar saham dari halaman resmi BEI, lalu unggah file CSV/XLSX yang memuat kolom Kode. Halaman resmi menampilkan lebih dari 900 saham; jumlah berubah mengikuti pencatatan/delisting.")
        st.link_button("Buka Daftar Saham BEI","https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham")
        idx_file=st.file_uploader("IDX official listing CSV/XLSX",type=["csv","xlsx","xls"],key="full_idx_file")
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
            st.caption("US directory excludes test issues and ETFs. It still includes non-common equity security types; review names/security types before using the entire list as common-stock universe.")
    with tab_broker:
        st.subheader("Broker Intelligence — Quant Terminal / Broker Export")
        st.caption("Upload broker summary CSV exported from an authorized feed or Quant Terminal. Required fields: date, ticker, broker, and net value or buy/sell values.")
        upload=st.file_uploader("Broker flow CSV",type=["csv"],key="broker_flow_file")
        source=st.text_input("Broker data provider / source",key="broker_flow_source")
        source_url=st.text_input("Source URL (optional)",key="broker_flow_url")
        classification=st.selectbox("Data classification",["LIVE_API","OFFICIAL_FILE","MANUAL_CSV","SIMULATED"],index=2,key="broker_flow_class")
        if st.button("Validate broker flow CSV",key="validate_broker_flow"):
            try:
                result=normalize_flow_csv(upload,source_name=source or "User uploaded broker feed",source_url=source_url,data_class=classification,flow_type="BROKER")
                st.session_state["broker_flow_import"]=result
                if not result["live_eligible"]: st.warning("Data SIMULATED: dilarang ditampilkan sebagai data broker aktual.")
                else: st.success(f"{len(result['records'])} broker-flow records valid.")
            except Exception as exc: st.error(f"Broker flow rejected: {type(exc).__name__}: {exc}")
        result=st.session_state.get("broker_flow_import")
        if result:
            st.caption(f"Classification: {result['data_class']} · Source: {result['source']} · SHA-256: {result['sha256']}")
            st.dataframe(result["records"],use_container_width=True,hide_index=True)
            if result["live_eligible"]: st.download_button("Download normalized broker flow",safe_csv_bytes(result["records"]),"broker_flow_normalized.csv","text/csv")
            else: st.error("Simulated data excluded from live/research export.")
    with tab_foreign:
        st.subheader("Foreign Flow — Official / Licensed Feed")
        st.caption("Format minimum: date, ticker, foreign buy and foreign sell; atau date, ticker, net value. Data foreign flow IDX juga dapat diekspor dari Stock Summary BEI bila kolom Foreign Buy/Sell tersedia.")
        st.link_button("IDX Stock Summary","https://www.idx.co.id/en/market-data/trading-summary/stock-summary")
        upload=st.file_uploader("Foreign flow CSV",type=["csv"],key="foreign_flow_file")
        source=st.text_input("Foreign flow provider / source",key="foreign_flow_source")
        source_url=st.text_input("Source URL (optional)",key="foreign_flow_url")
        classification=st.selectbox("Data classification",["OFFICIAL_FILE","LIVE_API","MANUAL_CSV","SIMULATED"],index=0,key="foreign_flow_class")
        if st.button("Validate foreign flow CSV",key="validate_foreign_flow"):
            try:
                result=normalize_flow_csv(upload,source_name=source or "User uploaded foreign-flow feed",source_url=source_url,data_class=classification,flow_type="FOREIGN")
                st.session_state["foreign_flow_import"]=result
                if not result["live_eligible"]: st.warning("Data SIMULATED: tidak dianggap foreign flow aktual.")
                else: st.success(f"{len(result['records'])} foreign-flow records valid.")
            except Exception as exc: st.error(f"Foreign flow rejected: {type(exc).__name__}: {exc}")
        result=st.session_state.get("foreign_flow_import")
        if result:
            st.caption(f"Classification: {result['data_class']} · Source: {result['source']} · SHA-256: {result['sha256']}")
            st.dataframe(result["records"],use_container_width=True,hide_index=True)
            if result["live_eligible"]: st.download_button("Download normalized foreign flow",safe_csv_bytes(result["records"]),"foreign_flow_normalized.csv","text/csv")
            else: st.error("Simulated data excluded from live/research export.")
