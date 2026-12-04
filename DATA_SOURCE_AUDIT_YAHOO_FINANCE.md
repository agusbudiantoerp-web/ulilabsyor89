# Audit sumber data pasar — Quant & Equity Engines

Tanggal audit: 4 Desember 2026

## Ringkasan status

| Engine / modul | Sumber yang ditemukan | Status |
|---|---|---|
| `projects/quant-terminal/server.py` | Yahoo Finance intraday + daily OHLCV CSV; Zapi opsional | Perlu refresh dataset; jika CSV valid belum tersedia, engine tetap memakai data simulasi |
| `projects/quant-terminal/streamlit_app.py` | Yahoo intraday dan historical sync | Diperkuat: banner simulasi, screener diblokir saat simulasi, refresh seluruh universe IDX + Global per batch 30 simbol |
| `Projects/idx-terminal/idx_server.py` | Yahoo Finance chart API | Sudah terhubung; quote yang gagal tidak diganti harga sintetis |
| `proyek-idx-terminal-server.py` | Yahoo Finance chart API | Sudah terhubung; server IDX alternatif/lama |
| `Projects/ai-equity-research/engine.py` | yfinance untuk harga dan fundamental | Sudah terhubung; analisis utama mengembalikan error jika histori harga kosong |
| `Projects/ai-equity-research-v2/engine.py` | yfinance untuk harga dan fundamental | Sudah terhubung; beberapa modul v2 memakai provider Yahoo dengan retry/cache |
| `Projects/ai-equity-research-v2/market_data_provider.py` | Yahoo Finance via yfinance | Sudah terhubung; retry terbatas, cache, rate-limit handling |
| `Projects/ai-equity-research-v2/technical_intelligence.py` | Yahoo OHLCV | Sudah terhubung; tanpa harga sintetis dan tidak mengarang broker/order flow |
| `Projects/ai-equity-research-v2/daily_signal_engine.py` | Yahoo provider | Sudah terhubung |
| `time-series/tsfa_historical_price_engine.py` | Yahoo Finance via yfinance | Sudah terhubung; normalisasi ticker dan validasi coverage |
| `time-series/TSFA_Dual_Market_V1_4.py` | Yahoo untuk IHSG/LQ45; CSV untuk indeks tanpa ticker publik terverifikasi | Terhubung dengan batasan; IDX30/Kompas100 memerlukan CSV tepercaya |

## Perubahan dalam audit ini

1. Quant Terminal menampilkan peringatan tingkat aplikasi bila `engine.SRC` bukan `CSV`. Hasil backtest, portfolio, dan Monte Carlo pada kondisi tersebut secara eksplisit dinyatakan sintetis.
2. Tab Yahoo History memiliki aksi **Update ALL market symbols from Yahoo Finance** untuk seluruh universe IDX dan Global yang terdaftar. Pengunduhan dilakukan dalam batch maksimal 30 simbol, lalu dataset dimuat ulang.
3. Screener tetap tidak dijalankan saat sumber engine bukan CSV.
4. Keterangan fungsi reload Quant Terminal diperbarui agar mencakup Yahoo Finance dan Zapi.

## Syarat agar Quant Terminal benar-benar menggunakan Yahoo

- Jalankan pembaruan universe dari tab **Yahoo History** pada aplikasi Streamlit.
- Periksa jumlah simbol berhasil dan tabel error provider.
- Pastikan **Engine source after reload = CSV** dan jumlah bar memadai.
- Jika masih `simulasi`, jangan memakai output backtest sebagai hasil historis pasar. Penyebabnya dapat berupa download gagal, ticker tidak tersedia, atau irisan tanggal bersama kurang dari 300 bar.
- Streamlit Community Cloud memakai filesystem lokal ephemeral; dataset CSV bisa hilang saat instance di-reset. Jalankan refresh ulang setelah reset.

## Batasan

Yahoo Finance adalah penyedia pihak ketiga, bukan feed resmi Bursa Efek Indonesia. Harga intraday dapat tertunda, candle harian berjalan belum tentu merupakan penutupan final, dan histori/fundamental dapat kosong, berubah, atau terkena rate limit. Verifikasi angka material terhadap data resmi IDX dan laporan emiten.

Engine Monte Carlo, portfolio simulation, stress test, PEVC, dan skenario proyek tetap merupakan model/simulasi. Mengganti input harga historis ke Yahoo tidak mengubah hasil simulasi menjadi prediksi atau data pasar live.