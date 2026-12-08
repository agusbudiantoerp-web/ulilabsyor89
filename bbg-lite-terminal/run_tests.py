import os, sys, tempfile, warnings
warnings.filterwarnings("ignore")
os.environ["BBG_CACHE"] = tempfile.mkdtemp(); os.environ["BBG_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__))); sys.path.insert(0, os.path.dirname(__file__))
import mock_env
from bbg_engine import core, ecst, ecfc, glco, cpfc, fa, ds, modl, rv
core._get = mock_env.fake_get
import pandas as pd; pd.set_option("display.width", 220, "display.max_columns", 14)
ok = 0
def t(name, fn):
    global ok
    try:
        r = fn(); ok += 1; print(f"PASS {name}", "" if r is None else f"-> {r}")
    except Exception as e:
        import traceback; print(f"FAIL {name}: {e}"); traceback.print_exc()
US = "United States of America"
t("ecst tree", lambda: (len(ecst.tree(US)), len(ecst.tree("Indonesia")["National Accounts (GDP)"]), ecst.tabs_for(US, "National Accounts (GDP)", "Real GDP by Expenditure")))
t("ecst key", lambda: ecst.key_indicators(US).shape)
t("ecst view", lambda: ecst.build_view(US, "National Accounts (GDP)", "Real GDP by Expenditure", "GDP Components", tf="QoQ% SAAR", freq="Quarterly").iloc[:3, :4].to_string())
t("ecst view ID", lambda: ecst.build_view("Indonesia", "National Accounts (GDP)", "Real GDP by Expenditure", "GDP Components").shape)
t("ecst generic", lambda: ecst.build_view("China", "Prices", "All indicators", "Indicators").shape)
t("ecst search", lambda: len(ecst.search_indicators("cpi")))
t("ecst reports", lambda: ecst.economic_reports(US).shape)
t("ecfc US", lambda: ecfc.forecast_table("United States")[0].iloc[:3].to_string())
t("ecfc ID IMF", lambda: ecfc.forecast_table("Indonesia", "International Monetary Fund")[0].shape)
t("ecfc BI empty", lambda: ecfc.forecast_table("Indonesia", "Bank Indonesia")[1])
t("ecfc quarterly", lambda: ecfc.forecast_table("United States", mode="Quarterly")[0].shape)
t("ecfc recession", lambda: ecfc.recession_probability("United States"))
t("glco perf", lambda: glco.glco_table("Performance").iloc[:3, :9].to_string())
t("glco IDR", lambda: glco.glco_table("Mov Avg", currency="IDR").shape)
t("glco spreads", lambda: glco.glco_table("Monthly Spreads").shape)
t("cpfc", lambda: cpfc.cpfc_table("Metals and Minerals")[0].iloc[:3, :8].to_string())
t("cpfc curve", lambda: cpfc.curve_analysis("Gold $/t oz").shape)
for tab, sub in [("Key Stats", s) for s in fa.KS_SUBS] + [("I/S", s) for s in fa.IS_SUBS] + [(x, None) for x in ("B/S", "C/F", "Ratios")]:
    t(f"fa {tab}/{sub}", lambda tab=tab, sub=sub: fa.fa_table("BBCA.JK", tab, sub).shape)
t("fa LTM/Q/S/IDR->USD", lambda: [fa.fa_table("BBCA.JK", "I/S", "BBG Adjusted", p, currency=c).shape for p, c in (("Quarterly", "FRC"), ("Semi-Annual", "FRC"), ("LTM", "FRC"), ("Annuals", "USD"))])
t("fa cols", lambda: list(fa.fa_table("BBCA.JK", "Key Stats", "BBG Adj Highlights").columns))
t("fa custom", lambda: fa.fa_table("BBCA.JK", "Custom", custom_rows=["Total Revenue"]).shape)
t("fa seg/addl/esg", lambda: (fa.segments("BBCA.JK")[0].shape, list(fa.addl("BBCA.JK")), fa.esg("BBCA.JK").shape))
t("fa bar", lambda: fa.ticker_bar("BBCA.JK")["price"])
t("modl", lambda: (modl.single_period("BBCA.JK", 2027)[0].iloc[:3, :7].to_string(), modl.multiple_periods("BBCA.JK", [2025, 2026, 2027]).shape, modl.single_measure("BBCA.JK", "eps", [2025, 2026, 2027]).shape))
def broker():
    modl.save_broker("BBCA.JK", "Maybank", "J. Chenlim", "buy", "2026-11-16", {"2027": {"eps": 542, "nim": 5.42}})
    return modl.single_period("BBCA.JK", 2027)[0].iloc[[0, 2], :].to_string()
t("modl broker", broker)
t("modl calc", lambda: modl.interactive_calculator(6075, 528, 12))
t("rv overview", lambda: rv.rv_overview("BBCA.JK", rv.PEER_UNIVERSE["Local"][:4]).shape)
for fn in (rv.rv_comp_sheets, rv.rv_esg, rv.rv_markets, rv.rv_eps_preview, rv.rv_ownership, rv.rv_credit):
    t(f"rv {fn.__name__}", lambda fn=fn: fn("BBCA.JK", rv.PEER_UNIVERSE["Local"][:4]).shape)
comps = rv.choose_comps("BBCA.JK", region="Local", max_n=5); t("rv comps", lambda: comps)
panel = rv.build_panel("BBCA.JK", comps)
t("eqrv comps", lambda: rv.eqrv_vs_comps("BBCA.JK", comps, "2Y", panel)["table"].drop(columns="3M Trend").to_string())
t("eqrv summary", lambda: rv.eqrv_vs_comps("BBCA.JK", comps, "2Y", panel)["summary"].shape)
t("eqrv group", lambda: rv.eqrv_group_dynamics("BBCA.JK", comps, "LF P/BV", "2Y", panel)["regression"])
t("eqrv self", lambda: rv.eqrv_vs_self("BBCA.JK")["table"].shape)
t("rv chart", lambda: rv.header_chart("BBCA.JK", comps, "LF P/BV", "2Y", panel).shape)
t("rv custom", lambda: rv.rv_custom("BBCA.JK", comps[:2], ["P/E", "Beta", "Debt/Equity %"]).shape)
def dstest():
    from reportlab.pdfgen import canvas
    return None
def ds_t():
    import io
    from pypdf import PdfWriter
    # PDF sederhana via reportlab bila ada, jika tidak lewati ekstraksi (uji logika BM25 dengan pages.json manual)
    m = {"id": "x1", "title": "BCA Annual Report 2025", "type": "Annual Report", "provider": "t", "date": "2026-02-12", "pages": 2, "path": "", "security": "BBCA", "tags": []}
    core.save_json("documents.json", [m]); import json
    json.dump(["Net interest margin rose to 5.8 percent while NPL ratio stayed low", "Digital banking and sustainability initiatives expanded"], open(os.path.join(ds.LIB, "x1.pages.json"), "w"))
    docs = ds.list_documents(security="BBCA.JK", types=["Annual Report"])
    r = ds.search('"net interest margin" -digital', docs); r2 = ds.search("sustainability OR margin", docs)
    ds.add_alert("NPL", "BBCA"); return (len(docs), len(r), len(r2), ds.trends(["margin"], docs).shape, ds.ask("what is NIM margin?", docs)["answer"][:40], ds.check_alerts())
t("ds", ds_t)
print(f"\n{ok} passed"); print("LOG tail:", core.LOG[-5:])