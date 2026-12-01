from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

# Secrets stay on the Streamlit server; never place API keys in source code or Git.
try:
    if st.secrets.get("ZAPI_KEY"):
        os.environ["ZAPI_KEY"] = str(st.secrets["ZAPI_KEY"])
    if st.secrets.get("ZAPI_BUDGET"):
        os.environ["ZAPI_BUDGET"] = str(st.secrets["ZAPI_BUDGET"])
except Exception:
    pass

import universe

WIB = ZoneInfo("Asia/Jakarta")
DATA_DIR = Path(os.environ.get("QT_DATA_DIR", APP_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("QT_DATA_DIR", str(DATA_DIR))
os.environ.setdefault("ZAPI_USAGE_FILE", str(DATA_DIR / "zapi_usage.json"))
os.environ.setdefault("ZAPI_BUDGET", "500")

# Import after environment setup so the client uses the configured quota file.
import zapi
import orderflow

st.set_page_config(page_title="Quant Terminal | Live Market", page_icon="📈", layout="wide")
st.markdown("""
<style>
.stApp {background: #080d19; color: #e6edff}
[data-testid="stSidebar"] {background: #0d1527}
div[data-testid="stMetric"] {background:#111d33;border:1px solid #233656;padding:12px;border-radius:10px}
.small-muted {color:#93a4c4;font-size:0.82rem}
div[data-testid="stDataFrame"] {border:1px solid #233656;border-radius:8px}
</style>
""", unsafe_allow_html=True)

st.title("QUANT TERMINAL")
st.caption("Live IDX Market Monitor · Pluang via Zapi · Streamlit control surface")

with st.sidebar:
    st.header("Koneksi data")
    key_input = st.text_input("Zapi API Key (hanya sesi ini)", type="password",
                              help="Lebih aman simpan permanen di Streamlit Cloud → App settings → Secrets.")
    if key_input.strip():
        os.environ["ZAPI_KEY"] = key_input.strip()
    has_key = bool(zapi.api_key())
    st.write("Koneksi API:", "🟢 Key tersedia" if has_key else "🔴 Belum dikonfigurasi")
    if not has_key:
        st.info("Tambahkan ZAPI_KEY pada Streamlit Secrets. Jangan commit key ke GitHub.")
    st.divider()
    symbols = st.multiselect("Watchlist IDX", options=sorted(set(universe.LQ45) | {"IHSG"}),
                             default=["BBCA", "BBRI", "BMRI", "TLKM", "ANTM"])
    if not symbols:
        symbols = ["BBCA"]
    symbols = symbols[:20]
    selected = st.selectbox("Fokus order flow", options=symbols, index=0)
    refresh_seconds = st.selectbox("Interval refresh", [60, 120, 300], index=2,
                                   format_func=lambda x: f"{x} detik")
    auto_refresh = st.toggle("Refresh otomatis", value=True)
    show_orderflow = st.toggle("Ambil order book + running trades", value=False,
                                help="Menambah dua endpoint API pada setiap pembaruan. Aktifkan bila kuota mencukupi.")
    st.caption("Harga multi-saham memiliki cache upstream ±30 detik; order book dan running trade ±15 detik. Default 5 menit untuk menghemat kuota.")

    st.divider()
    st.subheader("Kuota API")
    usage = zapi.usage()
    budget = zapi.budget()
    remaining = zapi.remaining()
    st.metric("Request bulan ini", f"{usage.get('count', 0)} / {budget}")
    st.progress(min(1.0, usage.get("count", 0) / max(1, budget)))
    st.caption(f"Sisa anggaran lokal: {remaining} request. Zapi menghitung biaya dalam Zap per endpoint; cek dashboard penyedia untuk angka resmi.")

st.markdown(
    "**Kualitas data:** panel ini hanya menampilkan sumber Zapi/Pluang. Jika API gagal atau key tidak ada, "
    "panel menampilkan status error—tidak mengganti data live dengan angka simulasi."
)

def _num(value):
    try:
        if value is None or value == "":
            return None
        if isinstance(value, str):
            value = value.replace(",", "")
        return float(value)
    except (TypeError, ValueError):
        return None


def _market_rows(payload):
    items = payload.get("items", []) if isinstance(payload, dict) else []
    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        last = _num(item.get("lastPrice"))
        prev = _num(item.get("previousClose"))
        change = ((last / prev) - 1) * 100 if last is not None and prev else None
        rows.append({
            "Kode": item.get("code", ""),
            "Last": last,
            "Bid": _num(item.get("bid")),
            "Ask": _num(item.get("ask")),
            "Open": _num(item.get("open")),
            "High": _num(item.get("high")),
            "Low": _num(item.get("low")),
            "Prev Close": prev,
            "Change %": change,
            "Volume (lembar)": _num(item.get("volume")),
        })
    return rows


def _fetch_market_snapshot(codes):
    return zapi.call("finance:pluang/summary", {"codes": ",".join(codes)}, ttl=30, timeout=30)


def _render_live_panel():
    if not zapi.api_key():
        st.warning("Live feed belum aktif. Isi ZAPI_KEY pada Secrets atau sidebar.")
        return

    received_at = datetime.now(WIB)
    try:
        snapshot = _fetch_market_snapshot(symbols)
        rows = _market_rows(snapshot)
        if rows:
            st.subheader("Market Watch")
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.warning("API berhasil dipanggil, tetapi tidak mengembalikan item quote untuk watchlist ini.")

        focus_row = next((r for r in rows if r["Kode"] == selected), {})
        last_price = focus_row.get("Last") or 0
        if not last_price:
            # Fallback to the quote endpoint's indicative price, still sourced from Pluang.
            quote = zapi.call("finance:pluang/quote", {"code": selected}, ttl=30, timeout=30)
            last_price = _num(quote.get("highestIndicativePrice")) or _num(
                (quote.get("keyStats") or {}).get("iep")
            ) or 0
        if last_price <= 0:
            raise RuntimeError(f"Tidak memperoleh harga terakhir/indikatif untuk {selected}.")

        if not show_orderflow:
            st.info("Order flow nonaktif untuk menghemat kuota. Aktifkan dari sidebar bila diperlukan.")
            return

        flow = orderflow.get(selected, last_price, big=300, small=20, win=300,
                             levels=10, source="zapi", want_brk=False)
        st.subheader(f"Order Flow · {selected}")
        a, b, c, d = st.columns(4)
        a.metric("Harga acuan", f"Rp {last_price:,.0f}")
        b.metric("Spread", f"{flow.get('spread', 0):,.0f}" if flow.get("spread") is not None else "—")
        c.metric("Imbalance buku", f"{flow.get('wimb', 0) * 100:+.1f}%")
        d.metric("Bias order flow", flow.get("label", "—"))
        st.caption(
            f"Sumber: {flow.get('src')} · transaksi terhitung: {flow.get('n', 0)} · "
            f"transaksi terakhir: {flow.get('last_trade') or 'belum ada'} · "
            f"pasar diperkirakan {'buka' if flow.get('market_open') else 'tutup'}."
        )

        left, right = st.columns(2)
        with left:
            st.markdown("**Bid depth (10 level)**")
            bids = flow.get("book", {}).get("bids", [])
            st.dataframe(pd.DataFrame(bids, columns=["Harga", "Lot"]) if bids else pd.DataFrame(),
                         use_container_width=True, hide_index=True)
        with right:
            st.markdown("**Ask depth (10 level)**")
            asks = flow.get("book", {}).get("asks", [])
            st.dataframe(pd.DataFrame(asks, columns=["Harga", "Lot"]) if asks else pd.DataFrame(),
                         use_container_width=True, hide_index=True)

        st.markdown("**Running trades terbaru**")
        tape = flow.get("tape", [])
        if tape:
            st.dataframe(pd.DataFrame(tape).rename(columns={
                "t": "Waktu", "price": "Harga", "lots": "Lot",
                "side": "Agresor", "big": "Lot besar"
            }), use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada running trade pada jendela data yang diterima.")

        if flow.get("gap"):
            st.warning("Ada kemungkinan gap pada running trade: tidak ditemukan overlap dengan batch sebelumnya.")
        if flow.get("conf", "").startswith("rendah"):
            st.caption("Confidence analisis rendah: jumlah sampel/arah komponen belum cukup kuat.")
        st.caption(
            f"Diterima aplikasi: {received_at:%d-%m-%Y %H:%M:%S} WIB · "
            "timestamp penerimaan lokal, bukan timestamp bursa. Feed Pluang memiliki cache upstream."
        )
    except Exception as exc:
        st.error(f"Live data gagal diperbarui: {exc}")
        st.warning("Tidak ada data simulasi yang ditampilkan sebagai pengganti feed live.")


if auto_refresh:
    @st.fragment(run_every=timedelta(seconds=refresh_seconds))
    def live_fragment():
        _render_live_panel()
    live_fragment()
else:
    _render_live_panel()

st.divider()
st.subheader("Data historis untuk backtest")
st.caption("Backfill mengambil riwayat harian IDX ke CSV lokal. Ini terpisah dari live quote/order flow.")
if st.button("Unduh riwayat harian 3 tahun untuk watchlist", disabled=not has_key):
    error = zapi.start_sync("backfill", symbols, str(DATA_DIR), years=3)
    if error:
        st.error(error)
    else:
        st.success("Backfill dimulai di background. Refresh halaman untuk melihat progres.")
if zapi.SYNC.get("running"):
    sync = zapi.SYNC
    st.info(f"Sinkronisasi {sync.get('mode')}: {sync.get('done', 0)}/{sync.get('total', 0)} · {sync.get('current', '')}")
elif zapi.SYNC.get("finished"):
    st.write(f"Hasil sinkronisasi: {zapi.SYNC.get('message')} · file ditulis: {zapi.SYNC.get('written', 0)}")
else:
    csv_count = len(list(DATA_DIR.glob("*.JK.csv")))
    st.caption(f"File historis tersedia: {csv_count} saham. Folder data pada hosting Streamlit bersifat sementara; unduh/backup bila diperlukan.")

st.caption("Catatan: data pasar tunduk pada keterlambatan, cache, lisensi, jam bursa, dan kuota penyedia. "
           "Analisis order flow adalah estimasi statistik, bukan identifikasi investor atau rekomendasi transaksi.")
