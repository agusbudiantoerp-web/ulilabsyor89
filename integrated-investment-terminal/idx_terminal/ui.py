import numpy as np, streamlit as st, plotly.graph_objects as go
UP, DN = "#2ee6a6", "#ff4d5e"
def fmt(v, d=2): return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def kpi(c, label, val, sub=""): c.markdown(f"<div class='kpi'><small>{label}</small><h3>{val}</h3><small>{sub}</small></div>", unsafe_allow_html=True)
def warn(m="Data live tidak tersedia (cek koneksi internet / versi yfinance)."): st.warning(m)
def show(df, pct=(), h=None):
    cols = [c for c in pct if c in df.columns]
    try:
        sty = df.style.format({c: "{:+.2f}%" for c in cols}, na_rep="–")
        if cols: sty = sty.map(lambda v: f"color:{UP if v >= 0 else DN}" if isinstance(v, (int, float, np.floating)) and v == v else "", subset=cols)
        st.dataframe(sty, hide_index=True, width="stretch", **({"height": h} if h else {}))
    except Exception: st.dataframe(df, hide_index=True, width="stretch", **({"height": h} if h else {}))
def dark(f, h=None, **kw):
    f.update_layout(template="plotly_dark", paper_bgcolor="#0b0b0c", plot_bgcolor="#0b0b0c", font=dict(size=13), margin=dict(t=40, b=10, l=10, r=10), height=h, **kw); return f
def spark(s, color=UP, h=80):
    f = go.Figure(go.Scatter(y=list(s), mode="lines", line=dict(color=color, width=1.6), fill="tozeroy", fillcolor="rgba(91,141,239,.10)"))
    f.update_layout(height=h, margin=dict(t=0, b=0, l=0, r=0), xaxis_visible=False, yaxis_visible=False, template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"); return f