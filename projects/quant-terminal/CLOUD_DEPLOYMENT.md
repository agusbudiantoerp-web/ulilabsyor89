# Quant Terminal — backend live di cloud

## Status saat ini

Blueprint Render sudah dibuat pada workspace Render yang terhubung:
- Blueprint: **Quant Terminal API**
- ID: `exs-dc8up4afngtc7399bcv0`
- Repository/branch: `agusbudiantoerp-web/ulilabsyor89` / `main`
- File konfigurasi: `projects/quant-terminal/render.yaml`

**Deployment belum dapat dilanjutkan:** Render menolak perencanaan resource dengan status `need_payment_info`. Blueprint sudah tercatat, tetapi belum membuat service atau resource berbayar. Pemilik akun perlu menambahkan metode pembayaran di Render terlebih dahulu. Setelah itu, rencana resource dapat dibuat dan ditinjau sebelum disetujui. Jangan menekan Apply bila rincian biaya belum diperiksa.

Frontend GitHub Pages sudah diarahkan ke backend berikut:

`https://ulilabsyor89-quant-terminal-api.onrender.com`

Pada pemeriksaan GitHub Actions terakhir (3 Desember 2026), alamat tersebut mengembalikan **HTTP 404** untuk `/api/health`. Artinya service Render dengan nama/domain tersebut belum tersedia atau belum berhasil di-deploy. Kode frontend dan file Blueprint di GitHub **tidak otomatis membuat service Render**.

## Arsitektur
- Frontend asli tetap di GitHub Pages: `https://agusbudiantoerp-web.github.io/ulilabsyor89/projects/quant-terminal/`.
- Backend Python berjalan sebagai layanan web terpisah di Render.
- Yahoo Finance diakses oleh backend melalui endpoint `/api/yahoo/market`; browser tidak mengakses Yahoo langsung.
- `ZAPI_KEY` dan `QT_API_ACCESS_TOKEN` disimpan sebagai environment variables di Render, bukan di GitHub atau browser.
- CSV historis dan catatan pemakaian Zapi disimpan pada persistent disk `/var/data`.

## Aktivasi backend (memerlukan tindakan pemilik akun Render)
Blueprint sudah dibuat pada workspace Render yang terhubung:
- Blueprint: **Quant Terminal API**
- Blueprint ID: `exs-dc8up4afngtc7399bcv0`
- Repository/branch: `agusbudiantoerp-web/ulilabsyor89` / `main`
- File: `projects/quant-terminal/render.yaml`

1. Buka [Render Billing](https://dashboard.render.com/billing) dan lengkapi metode pembayaran jika belum aktif. Percobaan plan pertama mengembalikan `need_payment_info`; belum ada service yang dibuat.
2. Buka [Render Blueprints](https://dashboard.render.com/blueprints), pilih Blueprint **Quant Terminal API** yang sudah ada. Jangan membuat Blueprint duplikat.
3. Jalankan Plan/Sync dan tinjau resource yang akan dibuat: `ulilabsyor89-quant-terminal-api`, region Singapore, plan Starter, persistent disk 1 GB.
4. Periksa rincian biaya sebelum menyetujui Apply. Jangan setujui jika resource atau biaya belum sesuai.
5. Jika integrasi Zapi digunakan, masukkan `ZAPI_KEY` langsung pada formulir Environment Render. Jangan kirim API key melalui chat dan jangan commit ke repository.
6. Setelah disetujui, tunggu build dan deploy selesai. Render akan membuat `QT_API_ACCESS_TOKEN` otomatis.
7. Pastikan domain service sama dengan `https://ulilabsyor89-quant-terminal-api.onrender.com`. Jika berbeda, ubah `QT_API_BASE` pada `projects/quant-terminal/qt-api-config.js` sesuai domain Render, lalu commit.
8. Periksa health endpoint hingga mengembalikan JSON dengan `"ok": true` dan `"service": "quant-terminal-api"`:
   - https://ulilabsyor89-quant-terminal-api.onrender.com/api/health
9. Periksa Yahoo Finance:
   - https://ulilabsyor89-quant-terminal-api.onrender.com/api/yahoo/market?codes=BBCA,BBRI,ACES
   - Respons harus berisi `"ok": true` dan baris kuotasi dengan harga serta timestamp.
10. Buka Quant Terminal di GitHub Pages. Untuk fitur Zapi, ambil `QT_API_ACCESS_TOKEN` dari Environment service Render dan masukkan saat terminal meminta token. Token hanya disimpan di session browser.
11. Jalankan backfill historis dari panel Zapi jika ingin mengisi persistent disk. Data lokal dari komputer tidak otomatis dipindahkan ke cloud.

## Pemeriksaan otomatis
Workflow `.github/workflows/quant-terminal-live-smoke.yml` memeriksa endpoint health, CORS origin yang tepat, dan kuotasi BBCA, BBRI, serta ACES. Ketiga simbol wajib memiliki harga positif, timestamp candle, dan status selain `STALE`; status `CLOSED` tetap dapat diterima ketika bursa tutup. Workflow gagal bila salah satu simbol hilang/tidak valid atau backend tidak tersedia. Validasi ini mencegah satu kuotasi yang kebetulan berhasil membuat seluruh monitor dinyatakan sehat.

## Batasan dan biaya
- GitHub Pages hanya menyajikan file statis; tidak menjalankan `server.py`.
- Blueprint menggunakan Render Starter dan persistent disk 1 GB yang berbayar. Biaya mengikuti tarif Render saat aktivasi.
- Yahoo Finance bukan jaminan feed 1–3 menit untuk saham IDX. Aplikasi menampilkan waktu candle, umur data, dan metadata keterlambatan yang tersedia.
- Zapi adalah agregator pihak ketiga, bukan feed resmi IDX. Polling bukan streaming tick-by-tick.
- Endpoint Yahoo bersifat publik-read pada backend; endpoint yang memakai kuota Zapi memerlukan token akses.
- CORS dibatasi ke origin GitHub Pages. CORS bukan autentikasi.
- Jangan commit API key, `zapi_key.txt`, `zapi_usage.json`, atau token akses ke GitHub.
