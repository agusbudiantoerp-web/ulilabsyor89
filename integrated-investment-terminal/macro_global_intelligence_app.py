"""Standalone 3i Macro & Global Intelligence workspace entry point."""
import streamlit as st

from ui_theme import apply_workspace_theme
from macro_global_intelligence import render_macro_global_intelligence

apply_workspace_theme()

st.markdown(
    """<section class="aer-hero">
    <div class="aer-eyebrow">Advanced Equity Intelligence · IDX / US</div>
    <div class="aer-title">AI Equity Research Workspace</div>
    <div class="aer-subtitle">Institutional-style research, portfolio intelligence, valuation analytics and investment governance in one connected workspace.</div>
    <span class="aer-chip">LIVE RESEARCH WORKSPACE &nbsp;·&nbsp; MULTI-MARKET &nbsp;·&nbsp; AUDIT-AWARE</span>
    </section>""",
    unsafe_allow_html=True,
)
st.caption("Research decision-support platform · Data provenance and risk controls are integral to every workflow.")
st.warning("Platform riset dan pengambilan keputusan. Bukan nasihat investasi atau sistem eksekusi order.")

render_macro_global_intelligence()

st.markdown(
    """<div class="aer-footer">
    <div class="aer-footer-name">Agus Budianto Ulil Absyor S.T.,M.M.,M.LSCM.,M.AIB</div>
    <div class="aer-footer-copy">Copyright © 2026 · AI Equity Research V2</div>
    </div>""",
    unsafe_allow_html=True,
)
