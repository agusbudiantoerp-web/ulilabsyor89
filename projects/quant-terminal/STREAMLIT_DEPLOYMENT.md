# Quant Terminal — Streamlit Community Cloud

## Arsitektur baru

Quant Terminal tidak lagi menggunakan Render. Backend terpisah tidak diperlukan: aplikasi Streamlit menjalankan engine Python secara langsung dalam satu proses.

- Aplikasi: `streamlit_app.py`
- Engine riset/backtest: `server.py`
- Harga intraday: Yahoo Finance chart endpoint melalui `server.yahoo_market()`
- Order flow: opsional melalui Zapi jika `ZAPI_KEY` disimpan di Streamlit Secrets
- Frontend lama GitHub Pages tetap tersedia untuk tampilan analisis berbasis browser; monitor harga live diarahkan ke aplikasi Streamlit.

Tidak ada service Render atau persistent disk yang diperlukan.

## Deploy gratis ke Streamlit Community Cloud

1. Buka [Streamlit Community Cloud](https://share.streamlit.io/) dan login menggunakan akun GitHub yang memiliki akses ke repository ini.
2. Pilih **Create app** / **Deploy an app**.
3. Repository: `agusbudiantoerp-web/ulilabsyor89`.
4. Branch: `main`.
5. Main file path: `projects/quant-terminal/streamlit_app.py`.
6. Pilih subdomain aplikasi yang tersedia, misalnya `quant-terminal-ulilabsyor89`, lalu deploy.
7. Tunggu proses install dependencies dari `projects/quant-terminal/requirements.txt` dan startup selesai.
8. Simpan URL Streamlit yang diberikan. Setelah URL final tersedia, isi `QT_STREAMLIT_APP_URL` pada `projects/quant-terminal/qt-api-config.js` dengan URL tersebut agar tombol dari GitHub Pages langsung membuka aplikasi.

[Mulai deploy aplikasi ini di Streamlit Community Cloud](https://share.streamlit.io/deploy?repository=agusbudiantoerp-web%2Fulilabsyor89&branch=main&mainModule=projects%2Fquant-terminal%2Fstreamlit_app.py)

## Fitur yang tersedia

- IDX intraday monitor: BBCA, BBRI, BMRI, TLKM, ASII, ANTM, ADRO, AMMN, BREN, GOTO dan pilihan simbol lainnya.
- Harga, perubahan, high/low 5 hari, timestamp candle, umur data, delay provider, status market, serta error per simbol.
- Status `STALE` tidak dianggap sebagai kuotasi sehat; jika provider gagal, aplikasi menampilkan kegagalan dan tidak mengganti harga dengan simulasi.
- Strategy Lab: SMA crossover, MACD, RSI, Bollinger Bands, breakout volume, dan OBV.
- Backtest, equity curve, buy-and-hold comparison, metrik risiko, trade log, dan return bulanan.
- IDX universe scan dan order flow opsional.

## Secrets untuk Zapi (opsional)

Jika ingin mengaktifkan order flow Zapi:

1. Buka aplikasi di Streamlit Community Cloud.
2. Buka **App settings → Secrets**.
3. Tambahkan rahasia berikut dengan API key milik Anda:

```toml
ZAPI_KEY = "MASUKKAN_API_KEY_DI_STREAMLIT_SECRETS"
```

4. Simpan dan reboot aplikasi.

Jangan menaruh API key di file Python, JavaScript, GitHub, atau percakapan. Penggunaan endpoint Zapi dapat mengonsumsi kuota akun Zapi.

## Batasan operasional

- Streamlit Community Cloud menyediakan opsi hosting gratis dengan batas penggunaan dan resource. Aplikasi dapat tidur ketika tidak aktif dan membutuhkan waktu untuk bangun kembali.
- Filesystem aplikasi cloud bersifat sementara. File lokal, cache, dan catatan pemakaian tidak boleh dianggap sebagai penyimpanan permanen.
- Yahoo Finance dapat memberi data tertunda, menghilangkan candle, atau membatasi permintaan. Aplikasi menampilkan timestamp, umur, delay, dan status; bukan jaminan feed tick-by-tick.
- Backtest memakai CSV historis yang tersedia di folder data. Jika tidak ada data yang memenuhi syarat, engine memakai data simulasi dan aplikasi memberi peringatan. Hasil simulasi bukan kinerja pasar aktual.
- Streamlit app dan GitHub Pages adalah dua deployment berbeda. GitHub Pages tetap dapat digunakan untuk portfolio; aplikasi Streamlit menjadi terminal interaktif.

## Pengujian

GitHub Actions menjalankan:
- Python compile check
- unittest regression suite
- startup Streamlit headless dan pemeriksaan endpoint health lokal

Pemeriksaan lokal di GitHub Actions tidak menggantikan verifikasi URL aplikasi Streamlit setelah deploy.
