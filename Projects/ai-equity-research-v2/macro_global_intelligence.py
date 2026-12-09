"""Macro, news and market-impact intelligence for IDX and US equities."""
from __future__ import annotations
import csv, io, re, time, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
import requests
from macro_official_integrations import fetch_bi_policy_rate, fetch_bps_inflation, fetch_official_economic_calendar, fetch_ticker_factor_sensitivity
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
    for section, label in [("fred","US MACRO SERIES · FRED"),("world_bank","INDONESIA & US MACRO · WORLD BANK")]:
        series_map = macro.get(section, {})
        if series_map:
            lines.extend(["", label])
            for name, rows in series_map.items():
                if rows:
                    latest = rows[-1]
                    lines.append(f"- {name}: {latest['value']:.5g} · observation {latest['date']}")
    for section, label in [("commodities","DAILY COMMODITY FUTURES"),("commodities_monthly","WORLD BANK MONTHLY COMMODITY BENCHMARKS"),("indices","GLOBAL EQUITY INDICES"),("fx","FOREIGN EXCHANGE")]:
        rows = macro.get(section, [])
        if rows:
            lines.extend(["", label])
            for row in rows:
                if row.get("value") is not None:
                    lines.append(f"- {row.get('name', row.get('symbol'))}: {row['value']:.5g} {row.get('unit', row.get('quote',''))} ({row.get('change_pct') or 0:+.2f}%) · {row.get('date')} · {row.get('source')}")
    lines.extend(["", "BULL / BASE / BEAR SCENARIOS",
        "BULL: disinflasi berlanjut, bank sentral memiliki ruang pelonggaran, USD melemah secara luas, dan pertumbuhan/permintaan komoditas membaik. Uji sensitivitas eksportir, bank, properti dan konsumer.",
        "BASE: data bergerak dekat konsensus, suku bunga dan kurs berfluktuasi dalam rentang, sehingga seleksi emiten dan kualitas neraca lebih dominan daripada tema makro.",
        "BEAR: inflasi atau yield naik, USD menguat, rupiah melemah, komoditas input melonjak atau risiko geopolitik/perdagangan meningkat. Uji tekanan biaya, refinancing, likuiditas dan arus modal.",
        "", "ANALYST CONSIDERATIONS",
        "- Headline sentiment and ticker mapping are screening signals, not verified causal market impacts.",
        "- Validate original releases, timestamps, issuer exposure, financial statements and current market prices.",
        "- BI Rate and monthly Indonesia CPI are not auto-substituted with non-equivalent proxies; enter verified official releases in the dashboard.",
        "- Data gaps, delayed quotes and stale observations must be treated as unavailable, not as zero.",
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
    """Send only to explicitly allowlisted chats and never expose the bot token in errors."""
    token, allowed = telegram_settings(secrets)
    if not token:
        raise RuntimeError("Token Telegram belum dikonfigurasi. Tambahkan token baru pada Streamlit Secrets.")
    if not allowed:
        raise RuntimeError("TELEGRAM_ALLOWED_CHAT_IDS kosong; pengiriman ditolak demi keamanan.")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    sent = 0
    for chat_id in sorted(allowed):
        for start in range(0, len(message), 3900):
            try:
                response = requests.post(
                    url,
                    json={
                        "chat_id": chat_id,
                        "text": message[start:start + 3900],
                        "disable_web_page_preview": True,
                    },
                    timeout=HTTP_TIMEOUT,
                )
            except requests.RequestException:
                raise RuntimeError("Koneksi ke Telegram gagal. Periksa koneksi aplikasi dan coba lagi.") from None

            # Do not use raise_for_status(): requests includes the full bot URL
            # (and therefore the secret token) in its HTTPError message.
            if response.status_code == 401:
                raise RuntimeError(
                    "Telegram menolak token bot (HTTP 401 Unauthorized). "
                    "Cabut token lama melalui @BotFather, buat token baru, lalu perbarui "
                    "telegram.bot_token pada Streamlit Secrets dan restart aplikasi."
                )
            if response.status_code == 403:
                raise RuntimeError(
                    "Telegram menolak akses (HTTP 403). Pastikan bot belum diblokir "
                    "dan TELEGRAM_ALLOWED_CHAT_IDS berisi chat ID tujuan yang benar."
                )
            if response.status_code == 400:
                raise RuntimeError(
                    "Telegram menolak format pesan atau chat ID (HTTP 400). "
                    "Periksa TELEGRAM_ALLOWED_CHAT_IDS dan isi pesan."
                )
            if response.status_code >= 500:
                raise RuntimeError("Layanan Telegram sedang bermasalah. Coba kembali beberapa saat lagi.")
            try:
                payload = response.json()
            except (ValueError, requests.exceptions.JSONDecodeError):
                raise RuntimeError("Telegram mengirim respons yang tidak dapat dibaca.") from None
            if response.status_code >= 400 or not payload.get("ok"):
                raise RuntimeError("Telegram API menolak pengiriman pesan. Periksa konfigurasi bot dan chat ID.")
            sent += 1
            time.sleep(0.05)
    return {"sent_messages": sent, "recipients": len(allowed)}

# Expanded cross-asset universe. Symbols are provider identifiers, not exchange guarantees.
COMMODITY_CATALOG = [
    {"name":"Gold","symbol":"GC=F","unit":"USD / troy oz","group":"Precious metals"},
    {"name":"Silver","symbol":"SI=F","unit":"USD / troy oz","group":"Precious metals"},
    {"name":"Platinum","symbol":"PL=F","unit":"USD / troy oz","group":"Precious metals"},
    {"name":"Palladium","symbol":"PA=F","unit":"USD / troy oz","group":"Precious metals"},
    {"name":"Copper","symbol":"HG=F","unit":"USD / lb","group":"Industrial metals"},
    {"name":"Crude Oil WTI","symbol":"CL=F","unit":"USD / barrel","group":"Energy & bulk"},
    {"name":"Crude Oil Brent","symbol":"BZ=F","unit":"USD / barrel","group":"Energy & bulk"},
    {"name":"Natural Gas","symbol":"NG=F","unit":"USD / MMBtu","group":"Energy & bulk"},
    {"name":"Corn","symbol":"ZC=F","unit":"US cents / bushel","group":"Agriculture"},
    {"name":"Wheat","symbol":"ZW=F","unit":"US cents / bushel","group":"Agriculture"},
    {"name":"Soybeans","symbol":"ZS=F","unit":"US cents / bushel","group":"Agriculture"},
]
GLOBAL_INDEX_CATALOG = [
    {"name":"IHSG / IDX Composite","symbol":"^JKSE","region":"Indonesia"},
    {"name":"LQ45","symbol":"^JKLQ45","region":"Indonesia"},
    {"name":"S&P 500","symbol":"^GSPC","region":"United States"},
    {"name":"Nasdaq Composite","symbol":"^IXIC","region":"United States"},
    {"name":"Dow Jones Industrial Average","symbol":"^DJI","region":"United States"},
    {"name":"Russell 2000","symbol":"^RUT","region":"United States"},
    {"name":"VIX","symbol":"^VIX","region":"United States"},
    {"name":"Nikkei 225","symbol":"^N225","region":"Japan"},
    {"name":"Hang Seng","symbol":"^HSI","region":"Hong Kong"},
    {"name":"Shanghai Composite","symbol":"000001.SS","region":"China"},
    {"name":"KOSPI","symbol":"^KS11","region":"South Korea"},
    {"name":"STI","symbol":"^STI","region":"Singapore"},
    {"name":"FTSE 100","symbol":"^FTSE","region":"United Kingdom"},
    {"name":"DAX","symbol":"^GDAXI","region":"Germany"},
    {"name":"CAC 40","symbol":"^FCHI","region":"France"},
    {"name":"S&P/ASX 200","symbol":"^AXJO","region":"Australia"},
    {"name":"BSE Sensex","symbol":"^BSESN","region":"India"},
    {"name":"Bursa Malaysia KLCI","symbol":"^KLSE","region":"Malaysia"},
]
FX_CATALOG = [
    {"name":"USD / IDR","symbol":"IDR=X","quote":"IDR per USD"},
    {"name":"EUR / USD","symbol":"EURUSD=X","quote":"USD per EUR"},
    {"name":"GBP / USD","symbol":"GBPUSD=X","quote":"USD per GBP"},
    {"name":"USD / JPY","symbol":"JPY=X","quote":"JPY per USD"},
    {"name":"USD / CNY","symbol":"CNY=X","quote":"CNY per USD"},
    {"name":"AUD / USD","symbol":"AUDUSD=X","quote":"USD per AUD"},
    {"name":"NZD / USD","symbol":"NZDUSD=X","quote":"USD per NZD"},
    {"name":"USD / CHF","symbol":"CHF=X","quote":"CHF per USD"},
    {"name":"USD / CAD","symbol":"CAD=X","quote":"CAD per USD"},
    {"name":"USD / SGD","symbol":"SGD=X","quote":"SGD per USD"},
    {"name":"USD / HKD","symbol":"HKD=X","quote":"HKD per USD"},
    {"name":"USD / INR","symbol":"INR=X","quote":"INR per USD"},
    {"name":"USD / KRW","symbol":"KRW=X","quote":"KRW per USD"},
    {"name":"USD / MYR","symbol":"MYR=X","quote":"MYR per USD"},
    {"name":"USD / THB","symbol":"THB=X","quote":"THB per USD"},
    {"name":"USD / PHP","symbol":"PHP=X","quote":"PHP per USD"},
    {"name":"USD / TWD","symbol":"TWD=X","quote":"TWD per USD"},
    {"name":"USD / ZAR","symbol":"ZAR=X","quote":"ZAR per USD"},
    {"name":"USD / MXN","symbol":"MXN=X","quote":"MXN per USD"},
    {"name":"USD / BRL","symbol":"BRL=X","quote":"BRL per USD"},
]
PINK_SHEET_FALLBACK_URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
PINK_SHEET_COLUMNS = {
    "Coal Australia": {"aliases":["coal australia","coal aus","coalaustralia"],"unit":"USD / metric tonne"},
    "Coal South Africa": {"aliases":["coal south africa","coal sa","coal safr","coalsouthafrica"],"unit":"USD / metric tonne"},
    "Nickel": {"aliases":["nickel"],"unit":"USD / metric tonne"},
    "Tin": {"aliases":["tin"],"unit":"USD / metric tonne"},
    "Palm Oil (CPO)": {"aliases":["palm oil","palmoil"],"unit":"USD / metric tonne"},
    "Gold": {"aliases":["gold"],"unit":"USD / troy oz"},
    "Silver": {"aliases":["silver"],"unit":"USD / troy oz"},
    "Copper": {"aliases":["copper"],"unit":"USD / metric tonne"},
    "Crude Oil Brent": {"aliases":["crude oil brent","oil brent","oilbrent"],"unit":"USD / barrel"},
    "Crude Oil WTI": {"aliases":["crude oil wti","oil wti","oilwti"],"unit":"USD / barrel"},
    "Natural Gas US": {"aliases":["natural gas us","gas us","naturalgasus","ngas us","ngasus"],"unit":"USD / MMBtu"},
    "Aluminum": {"aliases":["aluminum"],"unit":"USD / metric tonne"},
    "Iron Ore": {"aliases":["iron ore","ironore"],"unit":"USD / dry metric tonne"},
    "Zinc": {"aliases":["zinc"],"unit":"USD / metric tonne"},
    "Lead": {"aliases":["lead"],"unit":"USD / metric tonne"},
    "Rubber": {"aliases":["rubber"],"unit":"USD / kg"},
    "Coffee Arabica": {"aliases":["coffee arabica","coffee_arabica"],"unit":"USD / kg"},
    "Coffee Robusta": {"aliases":["coffee robusta","coffee_robusta"],"unit":"USD / kg"},
    "Cocoa": {"aliases":["cocoa"],"unit":"USD / tonne"},
    "Sugar": {"aliases":["sugar world","sugar wld","sugar"],"unit":"USD / kg"},
    "Rice Thai 5%": {"aliases":["rice thai 5","rice 5 thai"],"unit":"USD / tonne"},
    "Soybean Oil": {"aliases":["soybean oil","soybeanoil"],"unit":"USD / tonne"},
}

def _pink_sheet_download_url() -> str:
    """Resolve the current workbook URL from the official World Bank landing page."""
    try:
        html = _safe_get("https://www.worldbank.org/en/research/commodity-markets").text
        match = re.search(r'https?://thedocs\.worldbank\.org/[^"\s<>]+CMO-Historical-Data-Monthly\.xlsx', html)
        if match:
            return match.group(0).replace("&amp;", "&")
    except Exception:
        pass
    return PINK_SHEET_FALLBACK_URL

def fetch_world_bank_pink_sheet() -> list[dict]:
    """Monthly benchmark commodity prices from the World Bank Pink Sheet workbook."""
    import pandas as pd
    from io import BytesIO
    response = requests.get(_pink_sheet_download_url(), timeout=45, headers={"User-Agent": "AIEquityResearchV2/1.0"})
    response.raise_for_status()
    frame = pd.read_excel(BytesIO(response.content), sheet_name="Monthly Prices", header=4, engine="openpyxl")
    if frame.empty or len(frame.index) < 2:
        return []
    units = frame.iloc[0].to_dict()
    frame = frame.iloc[1:].copy()
    date_col = frame.columns[0]
    def parse_period(value):
        match = re.search(r"(\d{4})\s*M\s*(\d{1,2})", str(value), re.I)
        if not match:
            return None
        try:
            return datetime(int(match.group(1)), int(match.group(2)), 1).date()
        except ValueError:
            return None
    frame["_parsed_date"] = frame[date_col].map(parse_period)
    frame = frame[frame["_parsed_date"].notna()].sort_values("_parsed_date")
    normalized = {col: re.sub(r"[^a-z0-9]+", "", str(col).lower()) for col in frame.columns if col != "_parsed_date"}
    output = []
    for name, spec in PINK_SHEET_COLUMNS.items():
        selected = None
        for col, key in normalized.items():
            if any(re.sub(r"[^a-z0-9]+", "", alias.lower()) == key or
                   re.sub(r"[^a-z0-9]+", "", alias.lower()) in key for alias in spec["aliases"]):
                if "kernel" not in key:
                    selected = col
                    break
        if selected is None:
            output.append({"name":name,"symbol":None,"value":None,"change_pct":None,"date":None,
                           "unit":spec["unit"],"frequency":"Monthly","source":"World Bank Pink Sheet",
                           "status":"UNAVAILABLE"})
            continue
        series = pd.to_numeric(frame[selected], errors="coerce").dropna()
        if series.empty:
            output.append({"name":name,"symbol":str(selected),"value":None,"change_pct":None,"date":None,
                           "unit":str(units.get(selected) or spec["unit"]),"frequency":"Monthly",
                           "source":"World Bank Pink Sheet","status":"UNAVAILABLE"})
            continue
        idx = series.index[-1]
        latest_date = frame.loc[idx, "_parsed_date"]
        previous = float(series.iloc[-2]) if len(series) > 1 else None
        value = float(series.iloc[-1])
        output.append({"name":name,"symbol":str(selected),"value":value,
                       "change_pct":((value/previous)-1)*100 if previous else None,
                       "date":str(latest_date),"unit":str(units.get(selected) or spec["unit"]),
                       "frequency":"Monthly","source":"World Bank Pink Sheet","status":"OK"})
    return output

RATE_SERIES = [
    ("FEDFUNDS","Fed Funds Rate","%"),
    ("DGS2","US Treasury 2Y","%"),
    ("DGS10","US Treasury 10Y","%"),
    ("DGS30","US Treasury 30Y","%"),
    ("CPIAUCSL","US CPI Index (not YoY rate)","index"),
    ("UNRATE","US Unemployment Rate","%"),
]
OFFICIAL_CALENDAR_LINKS = OFFICIAL_CALENDAR_LINKS + [
    ("BI – RDG / BI Rate", "https://www.bi.go.id/id/publikasi/ruang-media/news-release/Default.aspx"),
    ("BPS – Berita Resmi Statistik", "https://www.bps.go.id/id/pressrelease.html"),
    ("ECB – Monetary policy & calendar", "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"),
    ("Bank of Japan – Monetary policy meetings", "https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm"),
    ("OPEC – Meetings & announcements", "https://www.opec.org/"),
]

def fetch_yahoo_catalog(catalog: list[dict], category: str, period: str = "5d") -> list[dict]:
    """Batch-fetch a catalog; retain unavailable rows instead of fabricating prices."""
    import yfinance as yf
    symbols = list(dict.fromkeys(item["symbol"] for item in catalog))
    try:
        data = yf.download(symbols, period=period, interval="1d", auto_adjust=True,
                           progress=False, threads=True, group_by="ticker")
    except Exception as exc:
        return [{**item, "category": category, "value": None, "change_pct": None,
                 "date": None, "source": "Yahoo Finance", "status": "UNAVAILABLE",
                 "error": str(exc)[:120]} for item in catalog]
    output = []
    for item in catalog:
        symbol = item["symbol"]
        try:
            if data is None or data.empty:
                raise ValueError("No observations returned")
            if hasattr(data.columns, "nlevels") and data.columns.nlevels > 1:
                if symbol in data.columns.get_level_values(0):
                    frame = data[symbol]
                elif symbol in data.columns.get_level_values(1):
                    frame = data.xs(symbol, axis=1, level=1)
                else:
                    raise ValueError("Ticker not returned by provider")
            else:
                frame = data
            close = frame["Close"]
            if getattr(close, "ndim", 1) > 1:
                close = close.iloc[:, 0]
            series = close.dropna()
            if len(series) < 1:
                raise ValueError("No recent close")
            last = float(series.iloc[-1])
            previous = float(series.iloc[-2]) if len(series) > 1 else None
            change = ((last / previous) - 1) * 100 if previous else None
            output.append({**item, "category": category, "value": last, "change_pct": change,
                           "date": str(series.index[-1].date()), "source": "Yahoo Finance",
                           "status": "OK" if change is not None else "LIMITED"})
        except Exception as exc:
            output.append({**item, "category": category, "value": None, "change_pct": None,
                           "date": None, "source": "Yahoo Finance", "status": "UNAVAILABLE",
                           "error": str(exc)[:120]})
    return output

def fetch_cross_asset_snapshot() -> dict:
    """Commodity, global equity-index and major FX observations."""
    return {
        "commodities": fetch_yahoo_catalog(COMMODITY_CATALOG, "COMMODITY"),
        "commodities_monthly": fetch_world_bank_pink_sheet(),
        "indices": fetch_yahoo_catalog(GLOBAL_INDEX_CATALOG, "INDEX"),
        "fx": fetch_yahoo_catalog(FX_CATALOG, "FX"),
    }

def build_smart_alerts(news: list[dict], macro: dict, move_threshold: float = 1.5) -> list[dict]:
    """Rule-based alert candidates; threshold is configurable and explicitly non-causal."""
    alerts = []
    for group in ("commodities", "commodities_monthly", "indices", "fx", "market"):
        for row in macro.get(group, []):
            change = row.get("change_pct")
            if change is not None and abs(float(change)) >= move_threshold:
                name = row.get("name") or row.get("indicator") or row.get("symbol")
                alerts.append({"kind":"MARKET MOVE", "key":f"{group}:{row.get('symbol') or name}:{row.get('date')}",
                    "title":f"{name} bergerak {change:+.2f}%", "detail":f"Nilai {row.get('value')} · {row.get('date')} · {row.get('source')}"})
    urgent_terms = ("bank indonesia", "bi rate", "federal reserve", "fed rate", "rate decision",
        "inflation", "inflasi", "rupiah", "default", "sanction", "sanksi", "war", "perang",
        "tariff", "tarif", "opec", "recession", "resesi", "emergency", "geopolit")
    for item in news:
        tagged = classify_news(item)
        haystack = (item.get("title","") + " " + item.get("summary","")).lower()
        if any(term in haystack for term in urgent_terms):
            alerts.append({"kind":"MACRO NEWS", "key":"news:"+item.get("url",""),
                "title":item.get("title","Headline macro penting"),
                "detail":f"{tagged['sentiment']} · {', '.join(tagged['sectors'])} · {item.get('url','')}"})
    return alerts

def build_smart_alert_message(alerts: list[dict], threshold: float = 1.5) -> str:
    lines = ["AI EQUITY RESEARCH V2 · SMART MACRO ALERT",
             f"Trigger: perubahan harian >= {threshold:.2f}% atau headline kebijakan/geopolitik prioritas."]
    for alert in alerts[:20]:
        lines.extend(["", f"[{alert['kind']}] {alert['title']}", alert["detail"]])
    lines.append("\nCatatan: alert berbasis aturan dan data provider; verifikasi sumber primer, waktu, likuiditas, dan eksposur emiten.")
    return "\n".join(lines)

def build_macro_snapshot() -> dict:
    snapshot = {"market": [], "fred": {}, "world_bank": {}, "errors": []}
    try:
        snapshot["market"] = fetch_market_proxies()
    except Exception as exc:
        snapshot["errors"].append("Market proxies: " + str(exc)[:180])
    for series, label, unit in RATE_SERIES:
        try:
            snapshot["fred"][label] = fetch_fred_series(series, 24)
        except Exception as exc:
            snapshot["errors"].append(f"{label}: " + str(exc)[:180])
    for country, country_label in [("IDN", "Indonesia"), ("USA", "United States")]:
        for indicator, indicator_label in [("NY.GDP.MKTP.KD.ZG", "GDP growth"), ("FP.CPI.TOTL.ZG", "CPI inflation")]:
            try:
                snapshot["world_bank"][country_label + " · " + indicator_label] = fetch_world_bank(country, indicator, 8)
            except Exception as exc:
                snapshot["errors"].append(f"{country_label} {indicator_label}: " + str(exc)[:180])
    try:
        snapshot.update(fetch_cross_asset_snapshot())
    except Exception as exc:
        snapshot["errors"].append("Cross-asset data: " + str(exc)[:180])
    snapshot["official"] = {}
    for key, loader in (("bi_rate", fetch_bi_policy_rate), ("bps_inflation", fetch_bps_inflation)):
        try:
            snapshot["official"][key] = loader()
        except Exception as exc:
            snapshot["official"][key] = {"status": "ERROR", "value": None, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}
    try:
        snapshot["official_calendar"] = fetch_official_economic_calendar()
    except Exception as exc:
        snapshot["official_calendar"] = {"events": [], "errors": [{"source": "calendar", "error": str(exc)[:160]}], "status": "ERROR"}
    return snapshot

def _render_market_table(st, pd, rows: list[dict], label: str):
    if not rows:
        st.info(f"Belum ada data {label}. Tekan Refresh cross-asset data.")
        return
    frame = pd.DataFrame(rows)
    if "status" in frame:
        st.caption(f"{int((frame['status'] == 'OK').sum())} dari {len(frame)} instrumen memiliki observasi dan perubahan harian.")
    preferred = [c for c in ("name","indicator","symbol","value","unit","quote","change_pct","date","source","status") if c in frame.columns]
    st.dataframe(frame[preferred], use_container_width=True, hide_index=True)

def render_macro_global_intelligence():
    import pandas as pd
    import streamlit as st
    from security_controls import require_permission
    require_permission(st.session_state.get("_auth_role", "viewer"), "run_analysis")
    st.subheader("Macro & Global Intelligence")
    st.caption("Institutional macro dashboard · Commodities · Global indices · FX · Economic calendar · Sector impact · AI research · Smart alerts")
    tabs = st.tabs(["Macro Dashboard", "Commodities", "Global Indices", "FX Monitor", "News & Impact", "Economic Calendar", "AI Reports & Alerts", "Quant Sensitivity"])
    st.session_state.setdefault("macro_news_cache", [])
    st.session_state.setdefault("macro_snapshot_cache", {})
    snap = st.session_state["macro_snapshot_cache"]
    with st.sidebar:
        st.caption("Macro data controls")
        if st.button("Refresh ALL macro & market data", key="macro_refresh_all"):
            with st.spinner("Mengambil data makro, komoditas, indeks, FX dan berita..."):
                st.session_state["macro_snapshot_cache"] = build_macro_snapshot()
                st.session_state["macro_news_cache"] = fetch_news(8)
            snap = st.session_state["macro_snapshot_cache"]
            st.success("Refresh selesai. Periksa timestamp dan status ketersediaan setiap instrumen.")
    with tabs[0]:
        st.markdown("#### Macro Economic Dashboard")
        if not snap:
            st.info("Klik Refresh ALL macro & market data di panel kiri untuk mengambil data.")
        else:
            market = snap.get("market", [])
            if market:
                st.markdown("**Market & currency proxies**")
                st.dataframe(pd.DataFrame(market), use_container_width=True, hide_index=True)
            st.markdown("**US monetary policy, inflation and Treasury curve**")
            rate_cols = st.columns(3)
            rate_items = list(snap.get("fred", {}).items())
            for i, (name, rows) in enumerate(rate_items):
                if rows:
                    with rate_cols[i % 3]:
                        st.metric(name, f"{rows[-1]['value']:.3g}", rows[-1]["date"])
            st.markdown("**Indonesia & US annual macro indicators**")
            wb = snap.get("world_bank", {})
            if wb:
                st.dataframe(pd.DataFrame([{"Indicator":k,"Latest year":v[-1]["date"],"Value (%)":v[-1]["value"],"Frequency":"Annual","Source":"World Bank"} for k,v in wb.items() if v]), use_container_width=True, hide_index=True)
            st.markdown("**Indikator resmi Indonesia · otomatis dari halaman BI/BPS**")
            official = snap.get("official", {})
            bi = official.get("bi_rate", {})
            bps = official.get("bps_inflation", {})
            oa, ob = st.columns(2)
            if bi.get("status") == "VERIFIED" and bi.get("value") is not None:
                oa.metric("BI-Rate / BI 7DRRR", f"{bi['value']:.2f}%", bi.get("date") or "Tanggal observasi tidak tersedia")
                oa.caption(f"Sumber: {bi.get('source')}")
            else:
                oa.warning("BI-Rate belum dapat dibaca otomatis dari halaman resmi. Nilai tidak diisi dengan proxy.")
            if bps.get("status") == "VERIFIED" and bps.get("value") is not None:
                ob.metric("Inflasi CPI Indonesia YoY", f"{bps['value']:.2f}%", bps.get("date") or "Tanggal rilis tidak tersedia")
                ob.caption(f"Sumber: {bps.get('source')}")
            else:
                ob.warning("Inflasi BPS belum dapat diparsing secara tidak ambigu. Periksa rilis resmi BPS.")
            st.caption("Status VERIFIED hanya diberikan bila nilai dapat diekstrak secara jelas dari halaman sumber resmi. Data yang gagal dibaca tetap UNAVAILABLE.")
            with st.expander("Input manual sementara (opsional)"):
                st.caption("Fallback sesi saja; tidak menggantikan data otomatis atau dianggap sebagai data terverifikasi.")
                with st.form("macro_official_id_form"):
                    bi_rate = st.number_input("BI-Rate / BI 7DRRR (%)", min_value=0.0, max_value=30.0, value=float(st.session_state.get("macro_bi_rate",0.0)), step=0.25, format="%.2f")
                    bps_inflation = st.number_input("Inflasi CPI Indonesia YoY (%)", min_value=-20.0, max_value=100.0, value=float(st.session_state.get("macro_bps_inflation",0.0)), step=0.1, format="%.2f")
                    release_date = st.date_input("Tanggal rilis resmi", key="macro_official_release_date")
                    official_saved = st.form_submit_button("Simpan angka manual sementara")
                if official_saved:
                    st.session_state["macro_bi_rate"] = bi_rate
                    st.session_state["macro_bps_inflation"] = bps_inflation
                    st.session_state["macro_official_release_saved"] = str(release_date)
                    st.success("Input manual tersimpan pada sesi ini dan tidak diberi status VERIFIED.")
                if "macro_official_release_saved" in st.session_state:
                    st.write(f"Manual BI-Rate: {st.session_state['macro_bi_rate']:.2f}% · Manual CPI YoY: {st.session_state['macro_bps_inflation']:.2f}% · {st.session_state['macro_official_release_saved']}")
            if snap.get("errors"):
                with st.expander("Data coverage & source errors"):
                    for error in snap["errors"]: st.warning(error)
        st.caption("Yahoo Finance market prices may be delayed. FRED and World Bank retain observation dates; World Bank macro series are annual and lagged. Data is not an executable trading feed.")
    with tabs[1]:
        st.markdown("#### Global Commodity Monitor")
        st.caption("Harga kontrak futures/proxy; unit dan kontrak dapat berbeda antar bursa. Coal, nickel, tin and CPO may be unavailable on Yahoo Finance.")
        st.markdown("**Daily futures / market proxies**")
        _render_market_table(st,pd,snap.get("commodities",[]),"komoditas harian")
        st.markdown("**Monthly benchmark prices – World Bank Pink Sheet**")
        _render_market_table(st,pd,snap.get("commodities_monthly",[]),"komoditas bulanan")
        st.caption("World Bank Pink Sheet publishes monthly averages in source-defined units; it is not an intraday futures quote.")
        st.markdown("**Official / primary reference links**")
        for label,url in [("World Bank Commodity Markets","https://www.worldbank.org/en/research/commodity-markets"),("LME – Nickel & Tin","https://www.lme.com/"),("Bursa Malaysia Derivatives – FCPO","https://www.bursamalaysia.com/trade/our_products_services/derivatives/commodity_derivatives/crude_palm_oil"),("Kemendag RI – Harga Internasional","https://satudata.kemendag.go.id/data-informasi/perdagangan-luar-negeri/harga-internasional")]:
            st.markdown(f"- [{label}]({url})")
    with tabs[2]:
        st.markdown("#### Global Equity Index Monitor")
        _render_market_table(st,pd,snap.get("indices",[]),"indeks")
        st.caption("Ticker indeks mengikuti simbol penyedia data dan dapat memiliki jam penutupan/time zone yang berbeda.")
    with tabs[3]:
        st.markdown("#### Global FX Monitor")
        st.caption("Perhatikan konvensi kuotasi: USD/JPY = JPY per USD, sedangkan EUR/USD = USD per EUR. Perubahan positif tidak memiliki arti yang sama untuk semua arah kuotasi.")
        _render_market_table(st,pd,snap.get("fx",[]),"FX")
    with tabs[4]:
        st.markdown("#### Indonesia & Global News / Sector Impact")
        if st.button("Fetch latest news", key="macro_fetch_news"):
            with st.spinner("Mengambil RSS berita nasional dan global..."):
                st.session_state["macro_news_cache"] = fetch_news(8)
        news = st.session_state["macro_news_cache"]
        st.caption(f"{len(news)} berita tersimpan pada sesi ini.")
        if news and st.button("Kirim ringkasan berita terbaru ke Telegram", key="macro_send_news"):
            try:
                result = send_telegram_message(build_news_digest(news), st.secrets)
                st.success(f"Ringkasan berita terkirim: {result['sent_messages']} pesan.")
            except Exception as exc: st.error(str(exc))
        if news:
            rows = []
            for item in map(classify_news,news):
                rows.append({"Published":item.get("published_at"),"Sentiment":item["sentiment"],"Headline":item["title"],"Region":item.get("region"),"Sector":", ".join(item["sectors"]),"Tickers":", ".join(item["tickers"]),"Source":item["url"]})
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            for item in map(classify_news,news[:12]):
                with st.expander(item["title"]+" · "+item["sentiment"]):
                    st.write(item["impact"])
                    st.markdown(f"[Buka berita asli]({item['url']})")
        else:
            st.info("Belum ada berita. Klik Fetch latest news atau Refresh ALL.")
    with tabs[5]:
        st.markdown("#### Economic Calendar")
        st.warning("Kalender otomatis mengambil tanggal dari halaman resmi. Waktu yang tidak diumumkan sumber ditandai TBC; tanggal tidak diperkirakan.")
        calendar_data = snap.get("official_calendar", {})
        calendar_events = calendar_data.get("events", [])
        st.caption(f"Status: {calendar_data.get('status', 'BELUM DIREFRESH')} · {len(calendar_events)} event terbaca · {calendar_data.get('sources_checked', 0)} sumber diperiksa.")
        if calendar_events:
            st.dataframe(pd.DataFrame(calendar_events), use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada event yang berhasil diparsing. Gunakan tautan resmi di bawah dan periksa status sumber.")
        if calendar_data.get("errors"):
            with st.expander("Calendar source errors"):
                st.dataframe(pd.DataFrame(calendar_data["errors"]), use_container_width=True, hide_index=True)
        for label,url in OFFICIAL_CALENDAR_LINKS: st.markdown(f"- [{label}]({url})")
        st.markdown("**Agenda manual dan pengingat Telegram**")
        with st.form("macro_event_form"):
            event_name=st.text_input("Nama peristiwa")
            event_date=st.date_input("Tanggal peristiwa")
            event_time=st.time_input("Waktu lokal Indonesia (WIB)")
            event_region=st.selectbox("Wilayah",["Indonesia","Amerika Serikat","Global","Eropa","Asia"])
            submitted=st.form_submit_button("Simpan agenda pada sesi")
        if submitted and event_name.strip():
            st.session_state.setdefault("macro_manual_events",[]).append({"name":event_name.strip(),"date":str(event_date),"time":str(event_time),"region":event_region})
            st.success("Agenda tersimpan pada sesi aplikasi ini.")
        for index,event in enumerate(st.session_state.get("macro_manual_events",[])):
            st.write(f"- {event['date']} {event['time']} WIB · {event['region']} · {event['name']}")
            if st.button("Kirim pengingat Telegram",key=f"macro_event_{index}"):
                try:
                    result=send_telegram_message(f"ECONOMIC EVENT REMINDER\n{event['date']} {event['time']} WIB · {event['region']}\n{event['name']}",st.secrets)
                    st.success(f"Pengingat terkirim: {result['sent_messages']} pesan.")
                except Exception as exc: st.error(str(exc))
    with tabs[6]:
        st.markdown("#### AI Macro Research & Smart Alerts")
        news=st.session_state["macro_news_cache"]
        if st.button("Generate Bull / Base / Bear macro report",type="primary",key="macro_report"):
            with st.spinner("Menyusun laporan berdasarkan data yang tersedia..."):
                st.session_state["macro_report_text"]=generate_ai_report(news,snap,st.secrets)
        report=st.session_state.get("macro_report_text","")
        if report:
            st.text_area("Macro research report",report,height=380)
            st.download_button("Download report (.txt)",report,file_name="macro_global_intelligence_report.txt",mime="text/plain")
            if st.button("Kirim laporan ke Telegram",key="macro_send_report"):
                try:
                    result=send_telegram_message(report,st.secrets)
                    st.success(f"Laporan terkirim: {result['sent_messages']} pesan.")
                except Exception as exc: st.error(str(exc))
        threshold=st.slider("Ambang perubahan harian untuk market alerts (%)",0.5,5.0,1.5,0.25,key="macro_alert_threshold")
        alerts=build_smart_alerts(news,snap,threshold)
        st.caption(f"{len(alerts)} alert candidate(s) saat ini. Alert berbasis aturan; bukan sinyal transaksi.")
        if alerts:
            st.dataframe(pd.DataFrame(alerts),use_container_width=True,hide_index=True)
            if st.button("Kirim Smart Macro Alerts ke Telegram",key="macro_send_smart_alerts"):
                try:
                    result=send_telegram_message(build_smart_alert_message(alerts,threshold),st.secrets)
                    st.success(f"Smart alerts terkirim: {result['sent_messages']} pesan.")
                except Exception as exc: st.error(str(exc))
        else:
            st.info("Belum ada alert yang melewati ambang atau aturan prioritas. Refresh data untuk evaluasi terbaru.")
        st.caption("Telegram cloud dashboard sends only after a button click. Scheduled alerts run from the local worker. Ollama on localhost is not reachable from Streamlit Cloud unless securely exposed.")


    with tabs[7]:
        st.markdown("#### Quantitative Macro Sensitivity · IDX / US")
        st.caption("OLS factor loading dari return harian saham terhadap perubahan USD/IDR, US Treasury 10Y, emas dan WTI. Ini adalah asosiasi historis, bukan bukti kausal atau prediksi.")
        portfolio_result = st.session_state.get("portfolio_result")
        portfolio_positions = portfolio_result.get("positions") if isinstance(portfolio_result, dict) else None
        if portfolio_positions is not None and not portfolio_positions.empty:
            st.success(f"Portfolio & Risk Management terdeteksi: {len(portfolio_positions)} posisi. Anda dapat memakai posisi tersebut sebagai universe analisis.")
            use_portfolio = st.checkbox("Gunakan posisi dari Portfolio & Risk Management", value=True, key="macro_use_portfolio")
        else:
            use_portfolio = False
            st.info("Untuk analisis portofolio, hitung posisi terlebih dahulu pada menu 3. Portfolio & Risk Management.")
        if use_portfolio and portfolio_positions is not None:
            selected_positions = portfolio_positions.copy()
            ticker_list = selected_positions["Ticker"].astype(str).tolist()
            market_map = dict(zip(selected_positions["Ticker"].astype(str), selected_positions["Market"].astype(str)))
        else:
            ticker_text = st.text_area("Ticker untuk analisis (pisahkan koma/baris baru; IDX boleh BBCA.JK, US misalnya AAPL)", value="BBCA.JK, BBRI.JK, BMRI.JK, AAPL, MSFT", key="macro_sensitivity_tickers")
            ticker_list = list(dict.fromkeys(x.strip().upper() for x in re.split(r"[,\n; ]+", ticker_text) if x.strip()))
            market_map = {ticker: ("IDX" if ticker.endswith(".JK") else "US") for ticker in ticker_list}
            selected_positions = None
        sens_period = st.selectbox("Periode estimasi", ["1y", "2y", "5y"], index=1, key="macro_sensitivity_period")
        if st.button("Hitung sensitivitas faktor makro", type="primary", key="macro_run_sensitivity"):
            if not ticker_list:
                st.warning("Masukkan minimal satu ticker.")
            else:
                with st.spinner("Mengunduh harga saham dan faktor makro untuk estimasi OLS..."):
                    sensitivity = fetch_ticker_factor_sensitivity(ticker_list, market_map, sens_period, 60)
                st.session_state["macro_sensitivity_result"] = sensitivity
        sensitivity = st.session_state.get("macro_sensitivity_result", [])
        if sensitivity:
            rows = []
            for item in sensitivity:
                rows.append({"Ticker": item.get("ticker"), "Market": item.get("market"), "Status": item.get("status"),
                    "Observations": item.get("observations", 0), "R-squared": item.get("r_squared"),
                    **{f"Beta {key}": value for key, value in item.get("betas", {}).items()},
                    "Error": item.get("error")})
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            if use_portfolio and portfolio_positions is not None and not portfolio_positions.empty:
                st.markdown("**Estimasi sensitivitas tertimbang untuk posisi portfolio**")
                sensitivity_map = {item.get("ticker"): item for item in sensitivity if item.get("status") == "ESTIMATED"}
                weighted_rows = []
                for currency, group in portfolio_positions.groupby("Currency"):
                    valid = [row for _, row in group.iterrows() if row["Ticker"] in sensitivity_map]
                    total = float(group["Market Value"].sum())
                    covered = float(sum(float(row["Market Value"]) for row in valid))
                    if not valid or total <= 0:
                        weighted_rows.append({"Currency": currency, "Coverage %": 0.0, "Status": "INSUFFICIENT_DATA"})
                        continue
                    factor_names = sorted({name for row in valid for name in sensitivity_map[row["Ticker"]].get("betas", {})})
                    weighted = {"Currency": currency, "Coverage %": covered / total * 100, "Status": "ESTIMATED"}
                    for factor in factor_names:
                        weighted[f"Portfolio beta {factor}"] = sum(
                            float(row["Market Value"]) / covered * sensitivity_map[row["Ticker"]]["betas"].get(factor, 0.0)
                            for row in valid
                        )
                    weighted_rows.append(weighted)
                st.dataframe(pd.DataFrame(weighted_rows), use_container_width=True, hide_index=True)
            st.caption("Beta faktor dihitung dari data harian yang overlap dan complete-case. Beta yield 10Y menunjukkan respons return saham terhadap perubahan yield dalam percentage points.")
        st.caption("Data harga menggunakan Yahoo Finance dan dapat tertunda. Hasil tidak menggantikan penilaian fundamental, stress test, atau risk limits.")
