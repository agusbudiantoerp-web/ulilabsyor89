import os, datetime as dt
import logging
import streamlit as st, pandas as pd, numpy as np
import data, uni, charts, pages_a as A, pages_b as B

logger = logging.getLogger(__name__)

st.set_page_config("Acquilla Capital Terminal", "▲", layout="wide")
st.markdown("""<style>html{font-size:15px}.block-container{padding:.8rem 1.4rem;max-width:100%}
[data-testid=stSidebar]{min-width:235px;max-width:235px}h1{font-size:1.7rem}h2{font-size:1.4rem}h3{font-size:1.2rem}
.kpi{background:#161618;border:1px solid #2a2a2e;border-radius:8px;padding:8px 12px;margin-bottom:6px}.kpi small{color:#8d9199;font-size:.8rem}.kpi h3{margin:0;font-size:1.45rem}
[data-testid=stMetricValue]{font-size:1.4rem}.up{color:#2ee6a6}.dn{color:#ff4d5e}</style>""", unsafe_allow_html=True)
DF, LIVE = data.live_df(uni.DF0)

SECTIONS = {"": [("Hari Ini", A.hari_ini, "📊"), ("Heatmap", lambda d: charts.heatmap(d), "🔥"), ("Grafik", lambda d: charts.grafik(d), "📈"), ("Screener", B.screener, "🔎"), ("Makro", A.makro, "🧭"), ("Keterbukaan Informasi", A.keterbukaan, "📣"), ("Kepemilikan", A.kepemilikan, "👥"), ("Rotasi IDX", B.rotasi, "🔄")],
 "PASAR DAN ALIRAN": [("Futures", A.futures, "🌐"), ("Aliran", A.aliran, "💱"), ("HSC", B.hsc, "🛡️")],
 "FUNDAMENTAL": [("Kuantamental", B.kuant, "🧮"), ("Investasi Dividen", B.dividen, "💰")],
 "GRUP DAN DAFTAR": [("Tema", B.tema, "🏷️"), ("Grup usaha", B.grup, "🏢"), ("Daftar", A.daftar, "📋"), ("Laporan", A.laporan, "📄")],
 "MILIK ANDA": [("Portofolio", A.portofolio, "💼"), ("Watchlist", A.watchlist, "⭐")]}
FN = {t: f for sec in SECTIONS.values() for t, f, _ in sec}

def mk(fn):
    def run():
        try: fn(DF)
        except Exception as exc:
            logger.error("IDX page failed (%s).", type(exc).__name__)
            st.error("Halaman gagal dimuat. Detail teknis tidak ditampilkan demi keamanan.")
    return run

def header(PG=None):
    c = st.columns([1.7, 2.2, 1.6, 2.4, 1.6])
    c[0].markdown("#### ▲ ACQUILLA CAPITAL  \n**TERMINAL**")
    q = c[1].selectbox("Cari", uni.ALLK, index=None, placeholder="Cari ticker (buka grafik)…", label_visibility="collapsed", key="gs")
    if PG and q and q != st.session_state.get("gs_last"): st.session_state["gs_last"] = q; st.session_state["tk"] = q; st.switch_page(PG["Grafik"])
    vx = data.series("^VIX", "3mo"); ro = vx is not None and len(vx) > 0 and float(vx.iloc[-1]) < 22
    c[2].markdown(f"**Market:** <span class='{'up' if ro else 'dn'}'>● {'RISK-ON' if ro else 'RISK-OFF'}</span>", unsafe_allow_html=True)
    stt = "<span class='up'>● LIVE</span> Yahoo Finance (±15 mnt)" if LIVE and not data.STATE["stale"] else "<span style='color:#f5c542'>◐ data tersimpan (live gagal)</span>" if LIVE else "○ data contoh (feed live gagal)"
    c[3].markdown(stt, unsafe_allow_html=True); c[4].markdown((dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).strftime("%d %b %Y · %H:%M WIB"))

force = os.environ.get("ACQ_PAGE")
if force:
    header(); mk(FN[force])()
else:
    PG = {}; nav = {}
    for sec, items in SECTIONS.items():
        nav[sec] = []
        for t, f, ic in items: p = st.Page(mk(f), title=t, icon=ic, url_path=t.lower().replace(" ", "-")); PG[t] = p; nav[sec].append(p)
    pg = st.navigation(nav); sc = st.sidebar.slider("Skala tampilan (%)", 80, 140, 100, 5, key="scale")
    if sc != 100: st.markdown(f"<style>.stApp{{zoom:{sc / 100}}}</style>", unsafe_allow_html=True)
    header(PG); pg.run()