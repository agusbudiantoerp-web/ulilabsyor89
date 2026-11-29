"""Macro, news and market-impact intelligence for IDX and US equities."""
from __future__ import annotations
import csv, io, re, time, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
import requests
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

HTTP_TIMEOUT = 12
NEWS_FEEDS = [
    ("Indonesia · Ekonomi", "https://news.google.com/rss/search?q=" + quote_plus("ekonomi Indonesia BI inflasi rupiah APBN") + "&hl=id&gl=ID&ceid=ID:id", "ID"),
    ("Indonesia · Pasar Modal", "https://news.google.com/rss/search?q=" + quote_plus("BEI IHSG saham emiten OJK") + "&hl=id&gl=ID&ceid=ID:id", "ID"),
    ("Indonesia · Politik & Bisnis", "https://news.google.com/rss/search?q=" + quote_plus("Indonesia kebijakan pemerintah perdagangan industri energi") + "&hl=id&gl=ID&ceid=ID:id", "ID"),
    ("Global · Macro & Markets", "https://news.google.com/rss/search?q=" + quote_plus("global economy central bank inflation interest rates markets") + "&hl=en-US&gl=US&ceid=US:en", "GLOBAL"),
    ("Global · Geopolitics & Trade", "https://news.google.com/rss/search?q=" + quote_plus("geopolitics trade tariffs oil supply chain global economy") + "&hl=en-US&gl=US&ceid=US:en", "GLOBAL"),
    ("US · Federal Reserve & Economy", "https://news.google.com/rss/search?q=" + quote_plus("Federal Reserve US inflation jobs GDP economy") + "&hl=en-US&gl=US&ceid=US:en", "US"),
]
MACRO_PROXIES = {
    "IHSG": ("^JKSE", "IDX"), "S&P 500": ("^GSPC", "US"), "Nasdaq": ("^IXIC", "US"),
    "USD/IDR": ("IDR=X", "FX"), "US Dollar Index": ("DX-Y.NYB", "FX"),
    "US 10Y Treasury": ("^TNX", "RATES"), "Gold": ("GC=F", "COMMODITY"), "WTI Oil": ("CL=F", "COMMODITY"),
}
OFFICIAL_CALENDAR_LINKS = [
    ("Bank Indonesia", "https://www.bi.go.id/id/publikasi/ruang-media/news-release/Default.aspx"),
    ("BPS Indonesia", "https://www.bps.go.id/id"),
    ("Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    ("US Bureau of Labor Statistics", "https://www.bls.gov/schedule/"),
    ("US BEA", "https://www.bea.gov/news/schedule"),
    ("IMF", "https://www.imf.org/en/News"),
]

def _safe_get(url: str):
    response = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": "AIEquityResearchV2/1.0"})
    response.raise_for_status()
    return response

def _parse_date(value):
    if not value: return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception: return None

def fetch_news(max_per_feed: int = 8) -> list[dict]:
    items, seen = [], set()
    for label, url, region in NEWS_FEEDS:
        try:
            root = ET.fromstring(_safe_get(url).content)
            for node in root.findall(".//item")[:max_per_feed]:
                title, link = (node.findtext("title") or "").strip(), (node.findtext("link") or "").strip()
                if not title or not link or link in seen: continue
                seen.add(link)
                description = re.sub(r"<[^>]+>", " ", node.findtext("description") or "")
                items.append({"title": title, "url": link, "source": (node.findtext("source") or label).strip(),
                    "published_at": _parse_date(node.findtext("pubDate")), "region": region, "feed": label,
                    "summary": re.sub(r"\s+", " ", description).strip()[:500]})
        except Exception: continue
    items.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    return items

def fetch_fred_series(series_id: str, limit: int = 36) -> list[dict]:
    response = _safe_get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + quote_plus(series_id))
    valid = []
    for row in csv.DictReader(io.StringIO(response.text)):
        value = row.get(series_id, "")
        if value and value != ".":
            try: valid.append({"date": row.get("observation_date"), "value": float(value)})
            except (TypeError, ValueError): pass
    return valid[-limit:]

def fetch_world_bank(country: str, indicator: str, limit: int = 8) -> list[dict]:
    url = f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}?format=json&per_page=30"
    payload = _safe_get(url).json()
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]: return []
    values = [{"date": row.get("date"), "value": float(row["value"])} for row in payload[1] if row.get("value") is not None]
    return sorted(values, key=lambda x: x["date"])[-limit:]

def fetch_market_proxies(period: str = "1y") -> list[dict]:
    import yfinance as yf
    output = []
    for label, (ticker, category) in MACRO_PROXIES.items():
        try:
            frame = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True, threads=False)
            if frame is None or frame.empty: continue
            close = frame["Close"]
            if getattr(close, "ndim", 1) > 1: close = close.iloc[:, 0]
            series = close.dropna()
            if len(series) < 2: continue
            last, previous = float(series.iloc[-1]), float(series.iloc[-2])
            output.append({"indicator": label, "ticker": ticker, "category": category, "value": last,
                "change_pct": ((last / previous) - 1) * 100 if previous else None,
                "date": str(series.index[-1].date()), "source": "Yahoo Finance"})
        except Exception: continue
    return output

def classify_news(item: dict) -> dict:
    text = (item.get("title", "") + " " + item.get("summary", "")).lower()
    positive = ["surge", "rally", "growth", "record high", "beat estimates", "easing", "stimulus", "naik", "menguat", "tumbuh", "insentif", "pemulihan"]
    negative = ["crash", "crisis", "recession", "war", "sanction", "default", "selloff", "inflation rises", "hike", "melemah", "anjlok", "krisis", "perang", "sanksi", "defisit", "gagal bayar", "phk", "tarif"]
    p, n = sum(w in text for w in positive), sum(w in text for w in negative)
    sentiment = "POSITIF" if p > n else "NEGATIF" if n > p else "NETRAL / BELUM JELAS"
    mappings = [
        (["bank", "rate", "suku bunga", "fed", "bi rate", "rupiah", "yield"], "Perbankan & Keuangan", ["BBCA.JK", "BBRI.JK", "BMRI.JK"]),
        (["oil", "minyak", "gas", "coal", "batubara", "energy", "energi"], "Energi", ["MEDC.JK", "ADRO.JK", "PTBA.JK"]),
        (["gold", "emas", "copper", "nickel", "nikel", "commodity", "komoditas"], "Pertambangan & Komoditas", ["ANTM.JK", "INCO.JK", "MDKA.JK"]),
        (["technology", "tech", "semiconductor", "ai", "software"], "Teknologi", ["AAPL", "MSFT", "NVDA"]),
        (["consumer", "retail", "inflasi", "inflation", "purchasing"], "Konsumer", ["ICBP.JK", "INDF.JK", "UNVR.JK"]),
        (["trade", "tariff", "ekspor", "impor", "logistics", "perdagangan"], "Industri & Logistik", ["ASII.JK", "UNTR.JK"]),
    ]
    sectors, tickers = [], []
    for keywords, sector, symbols in mappings:
        if any(word in text for word in keywords):
            sectors.append(sector); tickers.extend(symbols)
    if not sectors: sectors, tickers = ["Dampak lintas sektor belum teridentifikasi"], []
    return {**item, "sentiment": sentiment, "sectors": sectors, "tickers": list(dict.fromkeys(tickers)),
        "impact": "Perlu verifikasi terhadap data emiten, eksposur pendapatan, biaya, utang, dan valuasi sebelum mengambil kesimpulan."}

def build_macro_snapshot() -> dict:
    snapshot = {"market": [], "fred": {}, "world_bank": {}, "errors": []}
    try: snapshot["market"] = fetch_market_proxies()
    except Exception as exc: snapshot["errors"].append("Market proxies: " + str(exc)[:180])
    for series, label in [("FEDFUNDS", "Fed Funds Rate"), ("CPIAUCSL", "US CPI"), ("UNRATE", "US Unemployment"), ("DGS10", "US 10Y Yield")]:
        try: snapshot["fred"][label] = fetch_fred_series(series, 24)
        except Exception as exc: snapshot["errors"].append(f"{label}: " + str(exc)[:180])
    for country, country_label in [("IDN", "Indonesia"), ("USA", "United States")]:
        for indicator, indicator_label in [("NY.GDP.MKTP.KD.ZG", "GDP growth"), ("FP.CPI.TOTL.ZG", "CPI inflation")]:
            try: snapshot["world_bank"][country_label + " · " + indicator_label] = fetch_world_bank(country, indicator, 8)
            except Exception as exc: snapshot["errors"].append(f"{country_label} {indicator_label}: " + str(exc)[:180])
    return snapshot

def build_research_report(news: list[dict], macro: dict) -> str:
    tagged = [classify_news(item) for item in news[:12]]
    positive = sum(x["sentiment"] == "POSITIF" for x in tagged)
    negative = sum(x["sentiment"] == "NEGATIF" for x in tagged)
    lines = ["AI MACRO & GLOBAL INTELLIGENCE", "Generated (UTC): " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        f"News sample: {len(tagged)} | Positive keyword signals: {positive} | Negative keyword signals: {negative}", "", "MACRO MARKET SNAPSHOT"]
    for row in macro.get("market", []):
        lines.append(f"- {row['indicator']}: {row['value']:.4g} ({row['change_pct']:+.2f}% daily) · {row['date']} · {row['source']}")
    lines.extend(["", "TOP NEWS & POTENTIAL IMPACT"])
    for item in tagged[:8]:
        lines.extend([f"- [{item['sentiment']}] {item['title']}", "  Sector: " + ", ".join(item["sectors"]) + " | Tickers: " + (", ".join(item["tickers"]) or "Belum dipetakan"), "  Source: " + item["url"]])
    lines.extend(["", "ANALYST CONSIDERATIONS", "- Headline sentiment is a screening signal, not a verified causal market impact.",
        "- Validate the original article, event date, issuer exposure, financial statements and current market prices.",
        "- Bull: policy easing / growth surprise; Base: consensus path; Bear: inflation, rates, FX or geopolitical shock.",
        "- This report is decision support, not investment advice."])
    return "\n".join(lines)


def generate_ai_report(news: list[dict], macro: dict, secrets=None) -> str:
    """Use configured Ollama when reachable; otherwise disclose deterministic fallback."""
    import os
    base_url = (os.getenv("OLLAMA_BASE_URL") or os.getenv("OLLAMA_URL") or "").strip()
    model = os.getenv("OLLAMA_MODEL", "gemma4:latest").strip()
    if secrets is not None:
        base_url = base_url or str(_secret_value(secrets, "ollama", "base_url") or _secret_value(secrets, "ollama", "url") or _secret_value(secrets, "OLLAMA_URL") or "").strip()
        model = str(_secret_value(secrets, "ollama", "model") or model).strip()
    if base_url:
        prompt = ("You are a cautious institutional macro research analyst. Write in Indonesian. "
            "Use only supplied facts; do not invent dates, values or causal links. Distinguish facts, "
            "interpretations and uncertainty. Explain IDX/US sector implications and Bull/Base/Bear scenarios. "
            "Cite every headline URL. State that this is not investment advice.\n\n" + build_research_report(news, macro))
        try:
            endpoint = base_url if base_url.rstrip("/").endswith("/api/generate") else base_url.rstrip("/") + "/api/generate"
            response = requests.post(endpoint,
                json={"model": model, "prompt": prompt, "stream": False}, timeout=int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300")))
            response.raise_for_status()
            answer = str(response.json().get("response", "")).strip()
            if answer: return "AI-ASSISTED REPORT · " + model + "\n\n" + answer
        except Exception as exc:
            return "OLLAMA UNAVAILABLE — RULE-BASED FALLBACK\nReason: " + str(exc)[:180] + "\n\n" + build_research_report(news, macro)
    return "RULE-BASED REPORT · OLLAMA NOT CONFIGURED\nConfigure OLLAMA_BASE_URL and OLLAMA_MODEL to enable LLM analysis.\n\n" + build_research_report(news, macro)

def build_news_digest(news: list[dict], limit: int = 10) -> str:
    tagged = [classify_news(item) for item in news[:limit]]
    lines = ["AI EQUITY RESEARCH V2 · MACRO & GLOBAL NEWS ALERT", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")]
    if not tagged: return "\n".join(lines + ["Tidak ada berita yang berhasil diambil."])
    for item in tagged:
        lines.extend(["", f"[{item['sentiment']}] {item['title']}",
            "Wilayah: " + item.get("region", "N/A") + " | Sektor: " + ", ".join(item["sectors"]),
            "Saham pantauan: " + (", ".join(item["tickers"]) or "Belum dipetakan"),
            "Sumber: " + item["url"]])
    lines.append("\nCatatan: sentimen berbasis kata kunci; validasi berita dan eksposur emiten sebelum mengambil keputusan.")
    return "\n".join(lines)

def _secret_value(secrets, *keys):
    current = secrets
    for key in keys:
        try: current = current.get(key) if hasattr(current, "get") else None
        except Exception: return None
    return current

def telegram_settings(secrets=None):
    import os
    token, allowed_raw = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").strip()
    if secrets is not None:
        token = token or str(_secret_value(secrets, "telegram", "bot_token") or _secret_value(secrets, "TELEGRAM_BOT_TOKEN") or "").strip()
        raw = _secret_value(secrets, "telegram", "allowed_chat_ids") or _secret_value(secrets, "TELEGRAM_ALLOWED_CHAT_IDS")
        if raw: allowed_raw = ",".join(map(str, raw)) if isinstance(raw, (list, tuple)) else str(raw)
    allowed = set()
    for value in allowed_raw.split(","):
        value = value.strip()
        if value:
            if not re.fullmatch(r"-?\d+", value): raise ValueError("Telegram allowlist harus berisi chat ID numerik.")
            allowed.add(value)
    return token, allowed

def send_telegram_message(message: str, secrets=None) -> dict:
    token, allowed = telegram_settings(secrets)
    if not token: raise RuntimeError("Token Telegram belum dikonfigurasi di Streamlit Secrets atau environment.")
    if not allowed: raise RuntimeError("TELEGRAM_ALLOWED_CHAT_IDS kosong; pengiriman ditolak demi keamanan.")
    url, sent = f"https://api.telegram.org/bot{token}/sendMessage", 0
    for chat_id in sorted(allowed):
        for start in range(0, len(message), 3900):
            response = requests.post(url, json={"chat_id": chat_id, "text": message[start:start + 3900], "disable_web_page_preview": True}, timeout=HTTP_TIMEOUT)
            response.raise_for_status()
            if not response.json().get("ok"): raise RuntimeError("Telegram API menolak pengiriman pesan.")
            sent += 1; time.sleep(0.05)
    return {"sent_messages": sent, "recipients": len(allowed)}

def render_macro_global_intelligence():
    import pandas as pd
    import streamlit as st
    from security_controls import require_permission
    require_permission(st.session_state.get("_auth_role", "viewer"), "run_analysis")
    st.subheader("3i · Macro & Global Intelligence")
    st.caption("Analisis makroekonomi, berita nasional dan global, kalender peristiwa, dampak sektor/saham, laporan riset dan Telegram alerts.")
    tabs = st.tabs(["Macro Dashboard", "Indonesia & Global News", "Economic Calendar", "Sector & Stock Impact", "AI Macro Reports & Alerts"])
    st.session_state.setdefault("macro_news_cache", [])
    st.session_state.setdefault("macro_snapshot_cache", {})
    with tabs[0]:
        st.markdown("#### Macro Economic Dashboard")
        if st.button("Refresh macro data", key="macro_refresh"):
            with st.spinner("Mengambil indikator pasar dan data makro..."): st.session_state["macro_snapshot_cache"] = build_macro_snapshot()
        snap = st.session_state["macro_snapshot_cache"]
        if not snap: st.info("Tekan Refresh macro data untuk mengambil data terbaru dari Yahoo Finance, FRED dan World Bank.")
        else:
            if snap.get("market"): st.dataframe(pd.DataFrame(snap["market"]), use_container_width=True, hide_index=True)
            cols = st.columns(2)
            for idx, (name, rows) in enumerate(snap.get("fred", {}).items()):
                if rows:
                    with cols[idx % 2]: st.metric(name, f"{rows[-1]['value']:.3g}", f"{rows[-1]['date']}")
            wb = snap.get("world_bank", {})
            if wb: st.dataframe(pd.DataFrame([{"Indicator": k, "Latest year": v[-1]["date"], "Value (%)": v[-1]["value"]} for k, v in wb.items() if v]), use_container_width=True, hide_index=True)
            if snap.get("errors"):
                with st.expander("Data coverage & source errors"):
                    for error in snap["errors"]: st.warning(error)
        st.caption("Market proxies: Yahoo Finance. US macro series: FRED. GDP/CPI annual series: World Bank; values may lag. Official BI/BPS/Fed sources are linked in Economic Calendar.")
    with tabs[1]:
        st.markdown("#### Indonesia & Global News")
        limit = st.selectbox("Headline per feed", [3, 5, 8, 12], index=2, key="macro_news_limit")
        if st.button("Fetch latest news", type="primary", key="macro_fetch_news"):
            with st.spinner("Mengambil RSS berita nasional dan global..."): st.session_state["macro_news_cache"] = fetch_news(limit)
        news = st.session_state["macro_news_cache"]
        st.caption(f"{len(news)} berita tersimpan pada sesi ini.")
        if news and st.button("Kirim ringkasan berita terbaru ke Telegram", key="macro_send_news"):
            try:
                result = send_telegram_message(build_news_digest(news), st.secrets)
                st.success(f"Ringkasan berita terkirim: {result['sent_messages']} pesan.")
            except Exception as exc:
                st.error(str(exc))
        if news:
            for item in [classify_news(x) for x in news]:
                with st.expander(f"{item['title']} · {item['sentiment']}"):
                    st.caption(f"{item['region']} · {item['source']} · {item.get('published_at') or 'Waktu publikasi tidak tersedia'}")
                    if item.get("summary"): st.write(item["summary"])
                    st.write("Sektor terkait: " + ", ".join(item["sectors"]))
                    st.write("Ticker pantauan: " + (", ".join(item["tickers"]) or "Belum terpetakan"))
                    st.write(item["impact"]); st.markdown(f"[Buka berita asli]({item['url']})")
        else: st.info("Belum ada berita di sesi ini. Klik Fetch latest news.")
    with tabs[2]:
        st.markdown("#### Economic Calendar")
        st.warning("Tanggal peristiwa tidak dibuat otomatis atau ditebak. Gunakan kalender resmi untuk tanggal rilis yang telah dikonfirmasi.")
        for label, url in OFFICIAL_CALENDAR_LINKS: st.markdown(f"- [{label}]({url})")
        st.markdown("**Catat agenda dan kirim pengingat Telegram**")
        with st.form("macro_event_form"):
            event_name = st.text_input("Nama peristiwa"); event_date = st.date_input("Tanggal peristiwa")
            event_time = st.time_input("Waktu lokal Indonesia (WIB)"); event_region = st.selectbox("Wilayah", ["Indonesia", "Amerika Serikat", "Global"])
            submitted = st.form_submit_button("Simpan agenda pada sesi")
        if submitted and event_name.strip():
            st.session_state.setdefault("macro_manual_events", []).append({"name": event_name.strip(), "date": str(event_date), "time": str(event_time), "region": event_region})
            st.success("Agenda tersimpan pada sesi aplikasi ini.")
        for index, event in enumerate(st.session_state.get("macro_manual_events", [])):
            st.write(f"- {event['date']} {event['time']} WIB · {event['region']} · {event['name']}")
            if st.button("Kirim pengingat Telegram", key=f"macro_event_{index}"):
                try:
                    result = send_telegram_message(f"ECONOMIC EVENT REMINDER\n{event['date']} {event['time']} WIB · {event['region']}\n{event['name']}", st.secrets)
                    st.success(f"Pengingat terkirim: {result['sent_messages']} pesan.")
                except Exception as exc: st.error(str(exc))
    with tabs[3]:
        st.markdown("#### Sector & Stock Impact Analysis")
        news = st.session_state["macro_news_cache"]
        if not news: st.info("Ambil berita terlebih dahulu pada tab Indonesia & Global News.")
        else:
            rows = [{"Tanggal": x.get("published_at"), "Sentimen": x["sentiment"], "Headline": x["title"], "Sektor": ", ".join(x["sectors"]), "Ticker": ", ".join(x["tickers"]), "Sumber": x["url"]} for x in map(classify_news, news)]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            st.caption("Pemetaan berbasis kata kunci untuk triase awal. Bukan rekomendasi transaksi dan bukan bukti dampak kausal.")
    with tabs[4]:
        st.markdown("#### AI Macro Research Reports")
        news, snap = st.session_state["macro_news_cache"], st.session_state["macro_snapshot_cache"]
        if st.button("Generate macro research report", type="primary", key="macro_report"):
            with st.spinner("Menyusun laporan; Ollama digunakan bila endpoint tersedia..."):
                st.session_state["macro_report_text"] = generate_ai_report(news, snap, st.secrets)
        report = st.session_state.get("macro_report_text", "")
        if report:
            st.text_area("Research report", report, height=360)
            st.download_button("Download report (.txt)", report, file_name="macro_global_intelligence_report.txt", mime="text/plain")
            if st.button("Kirim laporan berita & makro ke Telegram", key="macro_send_report"):
                try:
                    result = send_telegram_message(report, st.secrets)
                    st.success(f"Laporan Telegram terkirim: {result['sent_messages']} pesan ke {result['recipients']} penerima allowlist.")
                except Exception as exc: st.error(str(exc))
        else: st.info("Ambil berita dan macro data, kemudian generate laporan.")
        st.caption("Telegram dikirim hanya setelah tombol ditekan. Pengiriman otomatis terjadwal memerlukan worker lokal/cron yang aktif; Streamlit Cloud tidak menjalankan scheduler persisten.")
