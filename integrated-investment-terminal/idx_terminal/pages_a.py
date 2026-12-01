import calendar, datetime as dt
import numpy as np, pandas as pd, streamlit as st
import plotly.graph_objects as go, plotly.express as px
import data, uni, charts
from ui import kpi, show, fmt, spark, warn, dark, UP, DN

def _lines(items, period="6mo", key="ln", h=300):
    for (n, tk), c in zip(items, st.columns(len(items))):
        s = data.series(tk, period)
        if s is not None and len(s) > 2:
            f = go.Figure(go.Scatter(x=s.index, y=s.values, line=dict(width=1.6, color="#5b8def"))); c.plotly_chart(dark(f, h, title=n), width="stretch", key=f"{key}{tk}")
        else: c.warning(f"{n}: data live tidak tersedia")

COL = {"Dividen tunai": "#ff9f43", "Right issue & tender offer": "#f5c542", "Waran & perubahan saham": "#2ee6a6", "Rapat pemegang saham": "#ff6bcb", "Rilis ekonomi": "#8d9199"}
def _events(y, m):
    r = np.random.default_rng(y * 100 + m); J = list(COL); rows = []
    for d in range(1, calendar.monthrange(y, m)[1] + 1):
        if dt.date(y, m, d).weekday() >= 5: continue
        for _ in range(int(r.integers(1, 5))):
            j = J[int(r.choice(5, p=[.3, .05, .1, .1, .45]))]; rows.append((dt.date(y, m, d), j, str(r.choice(["Indonesia", "Amerika Serikat"])), str(r.choice(["Tinggi", "Sedang"])), f"{j} #{int(r.integers(100, 999))}"))
    return pd.DataFrame(rows, columns=["Tanggal", "Jenis", "Negara", "Kepentingan", "Peristiwa"])

def _kalender(key):
    m = st.session_state.setdefault(f"km_{key}", dt.date(2026, 12, 1)); a, b, c, d_ = st.columns([.5, .5, 1.2, 3])
    if a.button("‹", key=f"p{key}"): m = (m - dt.timedelta(days=1)).replace(day=1)
    if b.button("›", key=f"n{key}"): m = (m.replace(day=28) + dt.timedelta(days=5)).replace(day=1)
    st.session_state[f"km_{key}"] = m; c.markdown(f"**{calendar.month_name[m.month]} {m.year}**")
    v = d_.radio("Tampilan", ["Bulan", "Pekan", "Daftar"], horizontal=True, key=f"v{key}", label_visibility="collapsed")
    f1, f2 = st.columns(2); jn = f1.multiselect("Jenis", list(COL), list(COL), key=f"j{key}"); ng = f2.multiselect("Negara", ["Indonesia", "Amerika Serikat"], ["Indonesia", "Amerika Serikat"], key=f"g{key}")
    E = _events(m.year, m.month); E = E[E.Jenis.isin(jn) & E.Negara.isin(ng)]
    st.markdown(" · ".join(f"<span style='color:{COL[j]}'>● {j} <b>{int((E.Jenis == j).sum())}</b></span>" for j in COL), unsafe_allow_html=True)
    if v == "Bulan":
        h = "<table style='width:100%;border-collapse:collapse'><tr>" + "".join(f"<th style='padding:5px;color:#8d9199'>{x}</th>" for x in ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]) + "</tr>"
        for w in calendar.Calendar(0).monthdayscalendar(m.year, m.month):
            h += "<tr>"
            for dd in w:
                if dd == 0: h += "<td></td>"; continue
                ev = E[E.Tanggal == dt.date(m.year, m.month, dd)]; dots = "".join(f"<span style='color:{COL[j]}'>●</span>" for j in ev.Jenis.head(4))
                h += f"<td style='border:1px solid #2a2a2e;padding:5px;height:58px;vertical-align:top'>{dd}<br>{dots}</td>"
            h += "</tr>"
        st.markdown(h + "</table>", unsafe_allow_html=True)
    else:
        x = E if v == "Daftar" else E[(E.Tanggal >= m) & (E.Tanggal < m + dt.timedelta(days=7))]; show(x, h=320)
    st.caption("Jadwal contoh (belum terhubung ke kalender bursa/IDX).")

def _today(DF):
    C = data.CL(); cl = C["Close"] if C else None; b = cl["^JKSE"].dropna() if cl is not None and "^JKSE" in cl.columns else None
    c = st.columns([1.3, 1.1, 1, 1.1, 1.1, 1.2]); ch = None; d1 = last = 0.0; adv = dec = 0; fg = 50.0
    if cl is not None:
        jk = [x for x in cl.columns if x.endswith(".JK")]; ch = ((cl[jk].iloc[-1] / cl[jk].iloc[-2] - 1) * 100).dropna(); adv, dec = int((ch > 0).sum()), int((ch < 0).sum()); tv = (cl[jk] * C["Volume"][jk]).iloc[-1].dropna()
    if b is not None and len(b) > 30:
        last = float(b.iloc[-1]); d1 = (last / b.iloc[-2] - 1) * 100; d5 = (last / b.iloc[-6] - 1) * 100
        kpi(c[0], "IHSG", fmt(last), f"<span class='{'up' if d1 >= 0 else 'dn'}'>{d1:+.2f}% vs kemarin · {d5:+.1f}% 5D</span>"); c[0].plotly_chart(spark(b.tail(60)), width="stretch", key="sp_ihsg")
    else: kpi(c[0], "IHSG", "–", "data live tidak tersedia")
    if ch is not None:
        kpi(c[1], "Nilai (saham pantauan)", f"Rp{fmt(tv.sum() / 1e12)} T", " · ".join(f"{k[:-3]} {v / 1e9:,.0f}M" for k, v in tv.nlargest(3).items()))
        kpi(c[2], "Sebaran", f"<span class='up'>{adv}</span> <span class='dn'>{dec}</span>", f"{len(ch) - adv - dec} tidak berubah")
        pct = adv / max(adv + dec, 1) * 100; rs = float(charts.rsi(b).iloc[-1]) if b is not None and len(b) > 20 else 50.0; fg = 0.5 * rs + 0.5 * pct
        kpi(c[3], "Net IHSG 1M", f"{(b.iloc[-1] / b.iloc[-22] - 1) * 100:+.2f}%" if b is not None and len(b) > 22 else "–", f"RSI14 {rs:.0f}")
        g = go.Figure(go.Indicator(mode="gauge+number", value=round(fg), title={"text": "Fear & Greed (proxy)"}, gauge={"axis": {"range": [0, 100]}, "bar": {"color": UP if fg >= 50 else DN}})); c[4].plotly_chart(dark(g, 190), width="stretch", key="fg")
        if b is not None:
            rv = (b.pct_change().rolling(20).std() * np.sqrt(252) * 100).dropna().tail(60); f = go.Figure(go.Scatter(y=rv.values, line=dict(color="#ff9f43"))); f.add_hline(y=30.2, line=dict(dash="dot", color=DN)); f.add_hline(y=18.6, line=dict(dash="dot", color=UP)); c[5].plotly_chart(dark(f, 190, title=f"Volatilitas {rv.iloc[-1]:.1f}%"), width="stretch", key="vol")
    else: warn()
    if b is not None and ch is not None: st.info(f"**Ulasan hari ini (otomatis)** — IHSG {d1:+.2f}% ke {fmt(last)}; {adv} naik, {dec} turun dari {len(ch)} saham pantauan; Fear & Greed proxy {fg:.0f}/100.")
    a, k = st.columns([1.5, 1.2])
    with a:
        st.subheader("Global & makro hari ini"); R = data.returns([("USD/IDR", "USDIDR=X"), ("Indeks dolar", "DX-Y.NYB"), ("S&P 500", "^GSPC"), ("Hang Seng", "^HSI"), ("Nikkei 225", "^N225"), ("Batu bara Newcastle", "MTF=F"), ("Emas", "GC=F"), ("Brent", "BZ=F")])
        if R is not None: show(R, pct=["1D %", "1W %", "1M %", "YTD %"])
        else: warn()
    with k: st.subheader("Kalender pasar"); _kalender("hi")

def hari_ini(DF):
    t = st.tabs(["Hari ini", "Pasar", "Agenda", "Milik saya"])
    with t[0]: _today(DF)
    with t[1]: charts.heatmap(DF, tabs=False)
    with t[2]: _kalender("ag")
    with t[3]: watchlist(DF, "hi")

CB = [("Indonesia", "BI", 6.00, "3 naik beruntun · +125bp 12M", [4.75, 4.75, 5, 5.25, 5.5, 5.75, 6]), ("Amerika Serikat", "Fed", 3.875, "terakhir naik · kisaran 3,75–4,00%", [4.5, 4.25, 4, 3.75, 3.75, 3.875, 3.875]),
      ("Polandia", "NBP", 3.75, "9 turun beruntun · −50bp 12M", [4.5, 4.25, 4, 4, 3.75, 3.75, 3.75]), ("India", "RBI", 5.50, "terakhir naik", [6, 5.75, 5.5, 5.5, 5.25, 5.5, 5.5]), ("Australia", "RBA", 4.85, "5 naik beruntun · +125bp 12M", [3.6, 3.85, 4.1, 4.35, 4.6, 4.85, 4.85])]
def makro(DF):
    top = st.columns([1, 6]); reg = top[0].selectbox("Wilayah", ["Global", "Indonesia", "AS", "China"], label_visibility="collapsed")
    t = st.tabs(["Ringkasan", "Suku bunga", "Pasar", "Ekonomi", "Komoditas", "Perdagangan", "Lintas aset", "Fiskal & risiko", "Likuiditas", "Kalender"])
    with t[0]:
        for c, x in zip(st.columns(5), CB): kpi(c, f"{x[0]} · {x[1]}", f"{x[2]:.2f}%".replace(".", ","), x[3]); c.plotly_chart(spark(x[4]), width="stretch", key=f"cb{x[1]}")
        st.caption("Suku bunga bank sentral: data statis dari screenshot (tidak ada feed gratis).")
        R = data.returns([("VIX", "^VIX"), ("Indeks dolar", "DX-Y.NYB"), ("Brent", "BZ=F"), ("Emas", "GC=F"), ("USD/IDR", "USDIDR=X"), ("S&P 500", "^GSPC")])
        if R is not None:
            R = R.set_index("Nama"); st.info("**Ulasan (live)** — " + "; ".join(f"{n} {R.loc[n, 'Terakhir']:,.2f} ({R.loc[n, '1W %']:+.1f}% 1W, {R.loc[n, '1M %']:+.1f}% 1M)" for n in R.index))
        _lines([("VIX", "^VIX"), ("Indeks dolar", "DX-Y.NYB"), ("Brent", "BZ=F")], key="mk0")
    with t[1]:
        show(pd.DataFrame([(x[0], x[1], x[2], x[3]) for x in CB], columns=["Negara", "Bank sentral", "Suku bunga %", "Tren"]))
        _lines([("US 5Y", "^FVX"), ("US 10Y", "^TNX"), ("US 30Y", "^TYX")], key="mk1")
    with t[2]:
        R = data.returns([(n, k) for n, k in uni.FUTG["Indeks dunia"] + uni.FUTG["Indonesia"]])
        if R is not None: show(R, pct=["1D %", "1W %", "1M %", "YTD %"])
        else: warn()
    with t[3]:
        for c, (a, b_, s_) in zip(st.columns(3), [("Ekonomi tercakup", "52", "91,1% output dunia"), ("Pertumbuhan rata-rata", "3,37%", "naik 0,07 pp"), ("Inflasi rata-rata", "4,42%", "naik 0,09 pp")]): kpi(c, a, b_, s_)
        st.info(f"Wilayah: {reg}. Data PDB/inflasi/pengangguran resmi belum ada di feed gratis. Unggah CSV Anda sendiri di bawah untuk memplot.")
        up = st.file_uploader("CSV (kolom pertama = tanggal)", type="csv", key="mkcsv")
        if up is not None: x = pd.read_csv(up, index_col=0); st.plotly_chart(dark(px.line(x), 340), width="stretch", key="mkup")
    with t[4]:
        R = data.returns(uni.FUTG["Komoditas"])
        if R is not None: show(R, pct=["1D %", "1W %", "1M %", "YTD %"])
        else: warn()
        _lines([("Brent", "BZ=F"), ("Emas", "GC=F"), ("Batu bara", "MTF=F")], key="mk4")
    with t[5]: st.info("Neraca perdagangan dan ekspor-impor belum tersedia di feed gratis. Gunakan unggah CSV di tab Ekonomi.")
    with t[6]:
        R = data.returns([("IHSG", "^JKSE"), ("S&P 500", "^GSPC"), ("Nasdaq", "^IXIC"), ("Emas", "GC=F"), ("Brent", "BZ=F"), ("USD/IDR", "USDIDR=X"), ("US 10Y yield", "^TNX"), ("Bitcoin", "BTC-USD")])
        if R is not None: show(R, pct=["1D %", "1W %", "1M %", "YTD %"])
        else: warn()
    with t[7]:
        rows = []
        for n, tk in [("VIX", "^VIX"), ("US 10Y yield", "^TNX"), ("Indeks dolar", "DX-Y.NYB"), ("USD/IDR", "USDIDR=X")]:
            s = data.series(tk, "1y")
            if s is not None and len(s) > 30: rows.append((n, float(s.iloc[-1]), float((s < s.iloc[-1]).mean() * 100)))
        if rows: show(pd.DataFrame(rows, columns=["Indikator", "Level", "Persentil 1Y"])); st.caption("Persentil tinggi = tekanan risiko lebih besar dibanding setahun terakhir.")
        else: warn()
    with t[8]: _lines([("T-Bill 13W", "^IRX"), ("US 10Y", "^TNX"), ("Indeks dolar", "DX-Y.NYB")], key="mk8")
    with t[9]:
        show(pd.DataFrame({"Waktu": ["07:30", "09:00", "15:00", "19:30"], "Negara": ["CN", "ID", "ID", "US"], "Rilis": ["PMI Manufaktur", "Inflasi IHK", "Neraca Perdagangan", "Jobless Claims"], "Aktual": ["–", "–", "–", "–"]})); st.caption("Kalender makro contoh.")
        _kalender("mk")

KI = [("12:04", "SOCI", "Pengumuman dematerialisasi saham warkat", "Lainnya", "Pemegang warkat punya waktu hingga 6 Mei 2030 untuk dematerialisasi via PT Raya Saham Registra."),
 ("11:58", "BAJA", "Free float turun menjadi 10,55% akhir Oktober 2026", "Laporan registrasi", "Free float turun −5,25 pp; 284.720.423 saham free float."),
 ("11:36", "UCID", "RUPSLB 22 Desember 2026 ubah Dewan Komisaris", "RUPS", "RUPSLB pukul 10.00 WIB, suara atas perubahan susunan Dewan Komisaris."),
 ("11:33", "ARTA", "Rugi bersih menyempit 31,52% jadi Rp5,41 M pada 9M26", "Laporan keuangan", "Margin kotor melebar dari 66,39% menjadi 67,14%."),
 ("11:10", "PART", "Free float 28,44% akhir September 2026", "Laporan registrasi", "Sama dengan bulan sebelumnya; 810.594.054 saham dimiliki pemegang <5%."),
 ("11:09", "JMAS", "RUPST 22 Desember 2026 setujui laporan 2025 dan dividen", "RUPS", "RUPST membahas laporan tahunan dan dividen.")]
def keterbukaan(DF):
    st.subheader("Keterbukaan Informasi"); t = st.tabs(["Pengumuman emiten (contoh)", "Berita saham (live)"])
    with t[0]:
        a, b = st.columns(2); kat = a.selectbox("Kategori", ["Semua", "RUPS", "Laporan keuangan", "Laporan registrasi", "Lainnya"]); kd = a.selectbox("Saham", ["Semua"] + [x[1] for x in KI])
        L = [x for x in KI if (kat == "Semua" or x[3] == kat) and (kd == "Semua" or x[1] == kd)]
        if L:
            i = a.radio("Pengumuman", range(len(L)), format_func=lambda i: f"{L[i][0]} {L[i][1]} — {L[i][2]}"); x = L[i]
            b.markdown(f"### {x[1]}\n**{x[2]}**\n\n`{x[3]}`\n\n**Ringkasan (contoh):** {x[4]}\n\n_Periksa dokumen asli di IDX sebelum mengambil keputusan._")
        else: a.info("Tidak ada data.")
    with t[1]:
        k = st.selectbox("Saham", uni.ALLK, index=uni.ALLK.index("BBCA"), key="nws"); N = data.news(f"{k}.JK")
        if not N: warn("Berita tidak tersedia untuk saham ini.")
        for ti, pd_, u, su in N: st.markdown(f"**[{ti}]({u})**  \n<small>{pd_}</small>  \n{su[:240]}", unsafe_allow_html=True)

HOLD = ["BCA Sekuritas", "Samuel Sekuritas Indonesia", "Mulia Sukses Mandiri", "GOTO Gojek Tokopedia", "United Tractors", "Merdeka Copper Gold", "Indo Tambangraya Megah", "Harimas Tunggal Perkasa", "Primitias Ikota Jaya", "Henan Putihrai Asset Management"]
def kepemilikan(DF):
    top = st.columns([1.2, 5]); top[0].selectbox("Basis", ["Pemegang 5%", "Pemegang 1%"], label_visibility="collapsed"); st.caption("Data contoh (KSEI tidak menyediakan feed gratis).")
    t = st.tabs(["Pasar", "Saham", "Pemilik", "Aktivitas", "Bandingkan"]); r = np.random.default_rng(7)
    with t[0]:
        a, b = st.columns(2)
        with a: st.markdown("**Penambahan terbesar**"); show(pd.DataFrame({"Saham": ["DEWA", "GOLD", "NSSS", "AXIO", "SSIA", "JSPT", "GPRA", "GOTO", "NANO", "ERAA"], "Δ net pp": [5.41, 5.14, 1.55, .38, .06, .05, .05, .04, .03, .02], "Nilai net (Rp M)": [532.35, 16.8, 254.38, 3.17, 3.08, 1.34, .19, 10.14, .04, 2.06]}))
        with b: st.markdown("**Investor menambah**"); show(pd.DataFrame({"Investor": HOLD[:5], "Nilai net (Rp M)": [532.35, 226.26, 16.8, 10.14, 7.89]}))
        a.plotly_chart(dark(px.pie(values=[77.98, 22.02], names=["Lokal", "Asing"], hole=.6, title="Siapa pemegangnya (nilai)"), 300), width="stretch", key="kp1"); b.plotly_chart(dark(px.bar(x=[52.3, 72.5, 75.6], y=["Pemegang terbesar", "Tiga terbesar", "Semua 5%"], orientation="h", title="Konsentrasi register (%)"), 300), width="stretch", key="kp2")
    with t[1]:
        k = st.selectbox("Saham", DF.Kode, key="kps"); n = 6; w = r.dirichlet(np.ones(n)) * 80; d = pd.DataFrame({"Pemegang": ["Pengendali"] + list(r.choice(HOLD, n - 1, replace=False)), "%": np.sort(w)[::-1].round(2)})
        a, b = st.columns(2); a.dataframe(d, hide_index=True, width="stretch"); b.plotly_chart(dark(px.pie(d, values="%", names="Pemegang", hole=.5, title=f"{k}"), 320), width="stretch", key="kp3")
    with t[2]:
        h = st.selectbox("Pemilik", HOLD, key="kph"); ks = r.choice(DF.Kode, 6, replace=False); show(pd.DataFrame({"Saham": ks, "Kepemilikan %": r.uniform(5, 40, 6).round(2), "Δ 1 bulan pp": r.normal(0, 1.5, 6).round(2)}))
    with t[3]: show(pd.DataFrame({"Tanggal": [f"{25 - i % 5} Nov" for i in range(12)], "Investor": r.choice(HOLD, 12), "Saham": r.choice(DF.Kode, 12), "Aksi": r.choice(["Beli", "Jual"], 12), "Δ pp": r.normal(0, 1, 12).round(2)}))
    with t[4]:
        a, b = st.columns(2); k1 = a.selectbox("Saham A", DF.Kode, 0, key="kb1"); k2 = b.selectbox("Saham B", DF.Kode, 1, key="kb2")
        f = go.Figure([go.Bar(name=k1, x=["Terbesar", "Tiga terbesar", "Semua 5%"], y=[52, 72, 76]), go.Bar(name=k2, x=["Terbesar", "Tiga terbesar", "Semua 5%"], y=[34, 55, 61])]); st.plotly_chart(dark(f, 320, title="Konsentrasi (contoh)"), width="stretch", key="kp4")

def futures(DF):
    st.subheader("Futures & pasar global (Yahoo Finance, tertunda ±15 mnt)"); items = [x for v in uni.FUTG.values() for x in v]; R = data.returns(items)
    if R is None: warn(); return
    t = st.tabs(["Ringkasan"] + list(uni.FUTG)); cols = ["1D %", "1W %", "1M %", "YTD %"]
    with t[0]:
        c = st.columns(3); kpi(c[0], "Instrumen", str(len(R)), f"dalam {len(uni.FUTG)} grup"); kpi(c[1], "Gerak hari ini", f"<span class='up'>{int((R['1D %'] > 0).sum())}</span> naik · <span class='dn'>{int((R['1D %'] < 0).sum())}</span> turun", f"{int((R['1D %'] == 0).sum())} datar"); kpi(c[2], "Data", "Yahoo Finance", "tidak real-time")
        cc = st.columns(3)
        for i, (g, v) in enumerate(uni.FUTG.items()):
            with cc[i % 3]: st.markdown(f"**{g}**"); show(R[R.Nama.isin([n for n, _ in v])][["Nama", "Terakhir", "1D %"]], pct=["1D %"])
    for tab, (g, v) in zip(t[1:], uni.FUTG.items()):
        with tab: show(R[R.Nama.isin([n for n, _ in v])], pct=cols)

def aliran(DF):
    st.subheader("Aliran dana"); st.caption("Data contoh: net asing/broker butuh data bursa berbayar."); t = st.tabs(["Ringkasan", "Saham", "Broker"]); r = np.random.default_rng(3)
    with t[0]:
        a, b = st.columns([1, 2]); a.date_input("Tanggal", dt.date(2026, 11, 27)); a.metric("Net asing total", "Rp 769,2 M", "1 sesi net buy")
        sek = pd.Series({"Kesehatan": 40, "Properti": 1, "Transportasi": -.7, "Teknologi": -60.5, "Infrastruktur": -68.1}); b.plotly_chart(dark(px.bar(sek, orientation="h", color=sek > 0, color_discrete_map={True: UP, False: DN}, title="Keluasan sektor (Rp M)"), 300), width="stretch", key="al1")
        c1, c2 = st.columns(2); c1.markdown("**Broker net buy**"); show(pd.DataFrame({"Broker": ["BB", "IF", "LG", "CP", "AZ"], "Rp M": [61.1, 48.7, 43.4, 41.9, 28.8]})); c2.markdown("**Broker net sell**"); show(pd.DataFrame({"Broker": ["XC", "OD", "DX", "BQ", "PD"], "Rp M": [104.6, 66.4, 53.5, 47.9, 40.5]}))
    with t[1]: show(DF[["Kode", "Nama", "Sektor", "Harga", "Ubah %"]].assign(**{"Net asing (Rp M)": r.normal(0, 40, len(DF)).round(1)}), pct=["Ubah %"])
    with t[2]:
        k = st.selectbox("Ringkasan broker", DF.Kode, key="alb"); br = ["BB", "IF", "LG", "CP", "AZ", "XC", "OD", "DX", "BQ", "PD"]; v = r.normal(0, 30, 10).round(1)
        st.plotly_chart(dark(px.bar(x=br, y=v, color=v > 0, color_discrete_map={True: UP, False: DN}, title=f"Net broker {k} (Rp M)"), 320), width="stretch", key="al2")

def daftar(DF):
    st.subheader("Daftar saham"); C = data.CL()
    if not C: warn(); return
    cl = C["Close"]; cap = DF.set_index("Kode")["Kap (T)"].to_dict(); items = []
    if "^JKSE" in cl.columns: items.append(("IHSG (Indeks Harga Saham Gabungan)", "Indeks", cl["^JKSE"].dropna(), []))
    for s, g in DF.groupby("Sektor"): items.append((s, "Sektor", data.composite(cl, list(g.Kode)), list(g.Kode)))
    for cat in uni.THEMES.values():
        for n, tk in cat.items(): items.append((n, "Tema", data.composite(cl, tk), tk))
    for n, tk in uni.GROUPS.items(): items.append((n, "Grup usaha", data.composite(cl, tk), tk))
    rows = []
    for n, j, s, tk in items:
        if s is None or len(s) < 30: continue
        r = data.rets(s); rows.append({"Daftar": n, "Jenis": j, "Kap (T)": round(sum(cap.get(k, 0) for k in tk), 1) if tk else np.nan, "1D %": r["1D %"], "1W %": r["1W %"], "YTD %": r["YTD %"], "1Y %": r["1Y %"], "Saham": len(tk) if tk else 495})
    d = pd.DataFrame(rows); a, b = st.columns([3, 2]); q = a.text_input("Cari daftar (mis. Coal, Danantara, Keuangan)"); jn = b.radio("Jenis", ["Semua", "Indeks", "Sektor", "Tema", "Grup usaha"], horizontal=True)
    if jn != "Semua": d = d[d.Jenis == jn]
    if q: d = d[d.Daftar.str.contains(q, case=False)]
    show(d, pct=["1D %", "1W %", "YTD %", "1Y %"], h=560); st.caption("Return = rata-rata tertimbang sama dari saham pantauan di tiap daftar; kapitalisasi hanya untuk saham di universe.")

def laporan(DF):
    st.subheader("Laporan keuangan"); k = st.selectbox("Saham", uni.ALLK, index=uni.ALLK.index("BBCA"), key="lpk"); s = data.stmt(f"{k}.JK")
    if s is None or len(s) == 0: warn("Laporan keuangan tidak tersedia untuk saham ini."); return
    s = s.copy(); s.columns = [str(c)[:10] for c in s.columns]; want = [x for x in ["Total Revenue", "Gross Profit", "Operating Income", "Net Income"] if x in s.index]
    if want:
        f = go.Figure([go.Bar(name=w, x=list(s.columns)[::-1], y=(s.loc[w].values[::-1] / 1e9)) for w in want]); st.plotly_chart(dark(f, 340, title=f"{k} — kuartalan (miliar)", barmode="group"), width="stretch", key="lp1")
    st.dataframe((s / 1e9).round(1), width="stretch")

def watchlist(DF, key="wl"):
    st.subheader("Watchlist"); st.session_state.setdefault("wl_sel", ["BBCA", "BBRI", "BMRI", "TLKM", "ASII"]); sel = st.multiselect("Saham", uni.ALLK, key="wl_sel" if key == "wl" else "wl_sel2", default=None if key == "wl" else st.session_state["wl_sel"])
    R = data.returns([(k, f"{k}.JK") for k in sel]) if sel else None
    if R is not None: show(R.rename(columns={"Nama": "Kode"}), pct=["1D %", "1W %", "1M %", "YTD %"])
    else: st.info("Pilih saham, atau data live tidak tersedia.")

def portofolio(DF):
    st.subheader("Portofolio"); p = st.session_state.setdefault("pf", pd.DataFrame({"Kode": ["BBCA", "TLKM"], "Lot": [10, 20], "Harga beli": [5800.0, 1900.0]}))
    e = st.data_editor(p, num_rows="dynamic", width="stretch", key="pfed"); st.session_state["pf"] = e; e = e.dropna()
    if len(e) == 0: return
    q = data.quotes(tuple(f"{k}.JK" for k in e.Kode)) or {}; px_ = DF.set_index("Kode").Harga.to_dict()
    e = e.assign(Harga=[q.get(f"{k}.JK", (px_.get(k, np.nan),))[0] for k in e.Kode]); e["P/L %"] = ((e.Harga / e["Harga beli"] - 1) * 100).round(2); e["Nilai (Rp)"] = e.Lot * 100 * e.Harga
    show(e, pct=["P/L %"]); st.metric("Total nilai", "Rp " + fmt(float(e["Nilai (Rp)"].sum()), 0))