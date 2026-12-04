"""Dynamic exchange symbol directories for Quant Terminal.

IDX uses the exchange's public website stock-summary endpoint. US listings use
Nasdaq Trader's published nasdaqlisted.txt and otherlisted.txt directories.
These are symbol masters, not a guarantee that every symbol has Yahoo history.
"""
import csv
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

IDX_URL = "https://www.idx.co.id/umbraco/Surface/TradingSummary/GetStockSummary?start=0&length=2000"
US_URLS = {
    "NASDAQ": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "OTHER": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
}
FILE_NAME = "market_universe.json"


def _get(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; QuantTerminal/2.0)",
        "Accept": "application/json,text/plain,text/csv,*/*",
        "Referer": "https://www.idx.co.id/",
        "Origin": "https://www.idx.co.id",
    })
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8-sig")


def _records(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("data", "Items", "items", "replies", "Data"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            for nested in ("data", "Items", "items", "replies"):
                if isinstance(value.get(nested), list):
                    return value[nested]
    return []


def _clean_symbol(value):
    symbol = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,9}", symbol):
        return ""
    return symbol


def _is_common_equity(name):
    text = str(name or "").upper()
    excluded = (" WARRANT", "WARRANTS", "RIGHTS", "RIGHTS EXPIR", "UNIT ",
                " PREFERRED", "PREFERENCE SHARE", "DEBENTURE", "NOTE ",
                "NOTES ", "BOND", "ETN", "DEPOSITARY RECEIPT")
    return not any(token in text for token in excluded)


def refresh_market_universe(data_dir):
    """Fetch fresh IDX and US stock directories; save atomically; report provider failures."""
    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {"IDX": IDX_URL, "USA_NASDAQ": US_URLS["NASDAQ"], "USA_OTHER": US_URLS["OTHER"]},
        "IDX": [], "USA": [], "errors": [],
    }
    try:
        payload = json.loads(_get(IDX_URL))
        items = _records(payload)
        for item in items:
            if not isinstance(item, dict):
                continue
            code = _clean_symbol(item.get("StockCode") or item.get("stockCode") or item.get("code"))
            name = str(item.get("StockName") or item.get("stockName") or item.get("name") or "").strip()
            if code and code != "IHSG":
                result["IDX"].append({"symbol": code, "name": name, "exchange": "IDX", "yahoo_ticker": code + ".JK"})
        result["IDX"] = list({row["symbol"]: row for row in result["IDX"]}.values())
        if not result["IDX"]:
            raise ValueError("Endpoint IDX tidak mengembalikan daftar StockCode.")
    except Exception as exc:
        result["errors"].append({"market": "IDX", "error": str(exc)[:300]})

    for market, url in US_URLS.items():
        try:
            lines = _get(url).splitlines()
            reader = csv.reader(lines, delimiter="|")
            rows = list(reader)
            if not rows:
                raise ValueError("Directory kosong.")
            header = [x.strip().lower() for x in rows[0]]
            for row in rows[1:]:
                if not row or (row[0].startswith("File Creation Time")):
                    continue
                symbol = _clean_symbol(row[0])
                if not symbol:
                    continue
                if market == "NASDAQ":
                    name = row[1] if len(row) > 1 else ""
                    test = row[3] if len(row) > 3 else "Y"
                    etf = row[6] if len(row) > 6 else "Y"
                else:
                    name = row[1] if len(row) > 1 else ""
                    etf = row[4] if len(row) > 4 else "Y"
                    test = row[6] if len(row) > 6 else "Y"
                if str(test).strip().upper() != "N" or str(etf).strip().upper() == "Y":
                    continue
                if not _is_common_equity(name):
                    continue
                yahoo = symbol.replace(".", "-")
                result["USA"].append({"symbol": symbol, "name": str(name).strip(),
                                      "exchange": "NASDAQ" if market == "NASDAQ" else "US_OTHER",
                                      "yahoo_ticker": yahoo})
        except Exception as exc:
            result["errors"].append({"market": market, "error": str(exc)[:300]})
    result["USA"] = list({row["symbol"]: row for row in result["USA"]}.values())
    previous = load_market_universe(data_dir)
    if not result["IDX"] and previous.get("IDX"):
        result["IDX"] = previous["IDX"]
        result["errors"].append({"market": "IDX", "error": "Menggunakan master IDX tersimpan karena endpoint bursa gagal; refresh berikutnya untuk mencoba kembali."})
    if not result["USA"] and previous.get("USA"):
        result["USA"] = previous["USA"]
        result["errors"].append({"market": "USA", "error": "Menggunakan master USA tersimpan karena Nasdaq Trader gagal; refresh berikutnya untuk mencoba kembali."})
    if not result["USA"]:
        result["errors"].append({"market": "USA", "error": "Tidak ada simbol USA valid dari Nasdaq Trader."})

    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, FILE_NAME)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    os.replace(temp, path)
    result["file"] = FILE_NAME
    return result


def load_market_universe(data_dir):
    path = os.path.join(data_dir, FILE_NAME)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def universe_symbols(data):
    symbols = {}
    for market in ("IDX", "USA"):
        rows = data.get(market, []) if isinstance(data, dict) else []
        symbols[market] = [str(row.get("symbol", "")).upper() for row in rows
                           if isinstance(row, dict) and row.get("symbol")]
    return symbols


def yahoo_ticker_for(symbol, data):
    symbol = str(symbol).strip().upper()
    for market in ("IDX", "USA"):
        for row in data.get(market, []) if isinstance(data, dict) else []:
            if str(row.get("symbol", "")).upper() == symbol:
                return str(row.get("yahoo_ticker") or (symbol + ".JK" if market == "IDX" else symbol))
    return None
