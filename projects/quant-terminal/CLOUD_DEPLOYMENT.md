# Quant Terminal — backend live di cloud

## Penyebab belum live
GitHub Pages hanya meng-host HTML/CSS/JavaScript. Versi Pages menjalankan mesin analitik Python melalui Pyodide di browser, sehingga backtest dapat berjalan, tetapi tidak ada server tepercaya untuk menyimpan ZAPI_KEY, sinkronisasi CSV permanen, atau menjalankan polling Zapi di latar belakang. Order-flow Zapi dan snapshot live sebelumnya memang dinonaktifkan pada mode website.

## Arsitektur
- Frontend asli tetap di GitHub Pages.
- Backend Python berjalan sebagai layanan web terpisah di Render.
- ZAPI_KEY dan QT_API_ACCESS_TOKEN disimpan sebagai environment secrets di Render, bukan di GitHub atau browser.
- CSV historis disimpan pada persistent disk /var/data.
- CORS dibatasi ke origin GitHub Pages; endpoint live juga memerlukan access token.

## Aktivasi backend (memerlukan tindakan pemilik akun)
1. Di Render pilih New lalu Blueprint, hubungkan repository agusbudiantoerp-web/ulilabsyor89, dan pilih projects/quant-terminal/render.yaml.
2. Blueprint meminta ZAPI_KEY secara privat. Isi dari dashboard Zapi langsung di Render; jangan kirim ke ChatGPT atau commit ke repo.
3. Deploy service ulilabsyor89-quant-terminal-api. Render membuat QT_API_ACCESS_TOKEN otomatis. Simpan token tersebut secara privat; saat halaman web pertama kali meminta token, masukkan token itu. Token disimpan hanya pada session browser.
4. Pastikan URL layanan sesuai https://ulilabsyor89-quant-terminal-api.onrender.com. Bila Render memberi nama domain berbeda, perbarui QT_API_BASE pada qt-api-config.js dan commit.
5. Uji https://quant-terminal-api.onrender.com/api/health. Setelah ok:true, buka Quant Terminal di GitHub Pages, masukkan token akses backend, lalu uji koneksi Zapi.
6. Jalankan backfill historis dari panel Zapi. Persistent disk menjaga CSV di antara restart.

## Batasan dan biaya
- Blueprint menggunakan Render Starter dan persistent disk 1 GB (berbayar). Ini diperlukan untuk layanan selalu aktif dan penyimpanan persisten; jangan menganggap konfigurasi ini sudah ter-deploy hanya karena file ada di GitHub.
- Zapi adalah agregator pihak ketiga, bukan feed resmi IDX. Polling 15–300 detik bukan streaming tick-by-tick.
- Token akses backend dibagikan hanya kepada pengguna yang berhak. CORS bukan autentikasi; endpoint live memakai token rahasia server-side.
- Data historis lokal yang sebelumnya tersimpan di komputer tidak otomatis berpindah ke cloud. Lakukan backfill dari Zapi atau migrasikan data secara terpisah.
- Jangan commit API key, zapi_key.txt, zapi_usage.json, atau token akses ke GitHub.
