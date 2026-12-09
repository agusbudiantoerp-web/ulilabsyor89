"""Metallic-blue visual system for BBG-Lite Streamlit terminal."""
import streamlit as st

def apply_theme():
    st.markdown("""
    <style>
    :root {
      --bbg-bg:#071522; --bbg-panel:#0c2236; --bbg-panel2:#102d46;
      --bbg-steel:#2b638a; --bbg-cyan:#53c7f2; --bbg-silver:#c4d8e6;
      --bbg-muted:#87a5ba; --bbg-line:rgba(110,180,220,.20);
    }
    .stApp { background:
      radial-gradient(ellipse at 15% 0%, rgba(35,105,151,.22), transparent 38%),
      radial-gradient(ellipse at 90% 8%, rgba(39,145,190,.12), transparent 30%),
      linear-gradient(145deg,#06111d 0%,#091b2b 48%,#071522 100%); color:#d9e8f2; }
    .block-container { padding-top:1.15rem; padding-bottom:2.5rem; max-width:1600px; }
    h1,h2,h3 { color:#d8edf9 !important; letter-spacing:.02em; }
    h1 { font-weight:750 !important; text-shadow:0 0 24px rgba(83,199,242,.18); }
    [data-testid="stSidebar"] { background:linear-gradient(180deg,#0b2033,#071522 80%); border-right:1px solid var(--bbg-line); }
    [data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2 { color:#9bdcf7 !important; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label { color:#c3d9e8; }
    div[data-testid="stMetric"] { background:linear-gradient(145deg,rgba(22,57,83,.88),rgba(9,29,46,.92)); border:1px solid var(--bbg-line); border-radius:13px; padding:14px 16px; box-shadow:0 8px 28px rgba(0,0,0,.18), inset 0 1px rgba(255,255,255,.035); }
    div[data-testid="stMetricValue"] { color:#72d5fb !important; font-weight:750; }
    div[data-testid="stMetricLabel"] { color:#9bb8cb !important; }
    .stTabs [data-baseweb="tab"] { color:#9eb9cb; font-weight:650; }
    .stTabs [aria-selected="true"] { color:#70d6ff !important; border-bottom-color:#53c7f2 !important; }
    .stButton>button,.stDownloadButton>button { border:1px solid rgba(83,199,242,.42); background:linear-gradient(135deg,#17476b,#0d2b45); color:#e2f5ff; border-radius:9px; transition:all .18s ease; }
    .stButton>button:hover,.stDownloadButton>button:hover { border-color:#7cddff; color:#fff; box-shadow:0 0 18px rgba(83,199,242,.2); transform:translateY(-1px); }
    [data-testid="stDataFrame"],[data-testid="stTable"] { border:1px solid var(--bbg-line); border-radius:10px; overflow:hidden; }
    div[data-testid="stExpander"] { border:1px solid var(--bbg-line); border-radius:10px; background:rgba(11,32,50,.42); }
    .stTextInput input,.stNumberInput input,.stDateInput input,.stSelectbox [data-baseweb="select"] { background:#0a1d2d; }
    .bbg-topline { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:10px 15px; margin:0 0 18px 0; border:1px solid rgba(83,199,242,.25); border-radius:11px; background:linear-gradient(100deg,rgba(20,62,91,.82),rgba(8,27,43,.86)); box-shadow:inset 0 1px rgba(255,255,255,.04),0 10px 28px rgba(0,0,0,.16); color:#c5dfed; font-size:12px; letter-spacing:.11em; text-transform:uppercase; }
    .bbg-led { display:inline-block; width:7px; height:7px; margin-right:7px; border-radius:50%; background:#53d6a5; box-shadow:0 0 10px #53d6a5; }
    .bbg-card { height:100%; padding:16px; border:1px solid rgba(98,176,218,.22); border-radius:13px; background:linear-gradient(145deg,rgba(20,55,81,.82),rgba(8,27,43,.92)); box-shadow:0 10px 26px rgba(0,0,0,.16),inset 0 1px rgba(255,255,255,.035); }
    .bbg-card-kicker { color:#73c9ed; font-size:10px; letter-spacing:.14em; text-transform:uppercase; }
    .bbg-card-title { color:#e1f2fb; font-size:17px; font-weight:700; margin:5px 0; }
    .bbg-card-copy { color:#9bb7c9; font-size:12px; line-height:1.55; }
    .bbg-chip { display:inline-block; padding:4px 8px; border:1px solid rgba(83,199,242,.3); border-radius:20px; color:#91dfff; font-size:10px; letter-spacing:.08em; }
    .bbg-muted { color:#8eacbf; font-size:12px; }
    hr { border-color:rgba(110,180,220,.16) !important; }
    </style>
    """, unsafe_allow_html=True)
    st.markdown(
      '<div class="bbg-topline"><span><span class="bbg-led"></span>BBG-LITE · INSTITUTIONAL INTELLIGENCE TERMINAL</span><span>RESEARCH MODE&nbsp;&nbsp; / &nbsp;&nbsp;HUMAN REVIEW REQUIRED</span></div>',
      unsafe_allow_html=True
    )
