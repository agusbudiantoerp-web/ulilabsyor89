"""Streamlit interface for leakage-aware ML return prediction."""
from __future__ import annotations
import pandas as pd
import streamlit as st
from market_data_provider import YahooFinanceProvider
from ml_prediction_engine import train_walk_forward_predict
from market_engine import resolve_market_ticker
from ui_theme import render_page_hero
from security_controls import require_permission, record_audit_event

def render_ml_prediction() -> None:
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    render_page_hero("SUPERVISED LEARNING", "ML Return Prediction", "Chronological out-of-sample Random Forest return estimates. Separate from deterministic factor scoring and valuation-derived Target Price.", "RANDOM FOREST  ·  WALK-FORWARD  ·  MODEL GOVERNANCE")
    st.warning("ML Expected Return bukan DCF Intrinsic Value dan bukan Target Price. Prediksi hanya ditampilkan jika model mengalahkan baseline MAE pada pengujian out-of-sample kronologis.")
    c1,c2,c3,c4=st.columns(4)
    market=c1.selectbox("Market",["IDX","US"],key="ml_market")
    ticker=c2.text_input("Ticker", "BBCA" if market=="IDX" else "AAPL",key="ml_ticker").strip().upper()
    horizon=c3.selectbox("Horizon (trading sessions)",[20,60,120],index=0,key="ml_horizon")
    period=c4.selectbox("Historical bars",["5y","10y"],index=0,key="ml_period")
    minimum=st.number_input("Minimum labelled samples",min_value=100,max_value=1000,value=200,step=50,key="ml_min_samples")
    folds=st.selectbox("Walk-forward folds",[3,4,5],index=2,key="ml_folds")
    if st.button("Train & Validate Random Forest",type="primary",use_container_width=True,key="ml_run"):
        if not ticker:
            st.error("Ticker wajib diisi.")
        else:
            try:
                resolved=resolve_market_ticker(ticker,market)
                with st.spinner("Mengambil histori harga dan menjalankan chronological walk-forward validation..."):
                    bars=YahooFinanceProvider(cache_ttl_seconds=300).fetch_history(resolved["ticker"],period=period,interval="1d",auto_adjust=True)
                    if isinstance(bars.columns,pd.MultiIndex):
                        bars.columns=bars.columns.get_level_values(0)
                    bars=bars.loc[:,~bars.columns.duplicated()]
                    result=train_walk_forward_predict(bars,horizon=int(horizon),min_train_samples=int(minimum),n_splits=int(folds))
                    result["ticker"]=resolved["ticker"]
                    result["market"]=market
                    result["source"]="Yahoo Finance"
                    result["bar_count"]=len(bars)
                    st.session_state["ml_prediction_result"]=result
                try:
                    record_audit_event(st.session_state.get("_auth_subject_id",""),st.session_state.get("_auth_role",""),"ML_WALK_FORWARD_RUN","ml_prediction",resolved["ticker"],details={"horizon":int(horizon),"samples":result.get("sample_count",0),"available":result.get("available",False)})
                except Exception:
                    st.warning("Hasil analisis tersedia, tetapi audit event gagal dicatat.")
            except Exception as exc:
                st.error(f"ML training/validation gagal: {type(exc).__name__}: {exc}")
    result=st.session_state.get("ml_prediction_result") or {}
    if result:
        if result.get("available"):
            a,b,c,d=st.columns(4)
            a.metric("ML Expected Return",f"{result['expected_return_pct']:+.2f}%")
            b.metric("Horizon",f"{result['horizon_sessions']} sesi")
            c.metric("OOS MAE",f"{result['model_metrics']['mae']*100:.2f} pp")
            d.metric("Directional Accuracy",f"{result['model_metrics']['directional_accuracy_pct']:.1f}%")
            st.success(f"Model lolos baseline gate · {result['ticker']} · data sampai {result['prediction_as_of']}")
            st.caption(f"Histori: {result['bar_count']} bars · labelled samples: {result['sample_count']} · source: {result['source']}")
            st.subheader("Out-of-sample model vs baseline")
            st.dataframe(pd.DataFrame([{"model":"Random Forest",**result["model_metrics"]},{"model":"Training-mean baseline",**result["baseline_metrics"]}]),use_container_width=True,hide_index=True)
            st.subheader("Walk-forward folds")
            st.dataframe(pd.DataFrame(result["folds"]),use_container_width=True,hide_index=True)
            st.subheader("Feature importance")
            st.dataframe(pd.DataFrame(result["feature_importance"]),use_container_width=True,hide_index=True)
            st.info(result["warning"])
        else:
            st.error("Prediksi disembunyikan: "+str(result.get("reason","Validation gate failed.")))
            if result.get("model_metrics"):
                st.dataframe(pd.DataFrame([{"model":"Random Forest",**result["model_metrics"]},{"model":"Baseline",**result.get("baseline_metrics",{})}]),use_container_width=True,hide_index=True)
