# Tabel Skenario dan Hasil UAT

## Informasi Pengujian

| Item | Nilai |
|---|---|
| Tanggal pengujian |  |
| Penguji | Caryksha |
| Versi dashboard |  |
| Resolusi utama | 1366×768 |
| Resolusi kedua | 1920×1080 |
| Sumber data | Live PostgreSQL / CSV lokal / backup offline |

## Matriks UAT

| UAT ID | Skenario | Expected Result | Actual Result | Status | Bug ID | Screenshot |
|---|---|---|---|---|---|---|
| UAT-001 | Date range picker bebas | Rentang dapat dipilih dari 2024-01-01 sampai 2026-11-10 |  | Pass/Fail |  |  |
| UAT-002 | Preset 1 Bulan | Filter menampilkan periode satu bulan terakhir yang dipilih |  | Pass/Fail |  |  |
| UAT-003 | Preset Q1 2025 | Filter menampilkan Januari–Maret 2025 |  | Pass/Fail |  |  |
| UAT-004 | Preset YTD | Filter menampilkan periode 1 Januari sampai akhir data |  | Pass/Fail |  |  |
| UAT-005 | Preset Semua | Filter menampilkan seluruh rentang data |  | Pass/Fail |  |  |
| UAT-006 | Filter kelompok dan cascade komoditas | Komoditas berubah sesuai kelompok; pilihan lama dibersihkan |  | Pass/Fail |  |  |
| UAT-007 | Reset filter | Semua filter kembali ke nilai awal |  | Pass/Fail |  |  |
| UAT-008 | Agregasi Harian/Bulanan/Kuartalan | Grafik dan tabel berubah mengikuti granularitas |  | Pass/Fail |  |  |
| UAT-009 | Hover peta provinsi | Tooltip menampilkan provinsi, pulau, harga, inflasi, klaster, dan outlier |  | Pass/Fail |  |  |
| UAT-010 | Klik peta provinsi | Semua panel aktif mengikuti provinsi pilihan |  | Pass/Fail |  |  |
| UAT-011 | Peta dan ranking Top 5 | Toggle peta/ranking berfungsi dan menampilkan data yang sama |  | Pass/Fail |  |  |
| UAT-012 | Filter klaster Tinggi/Sedang/Aman | Tabel dan ringkasan mengikuti status klaster |  | Pass/Fail |  |  |
| UAT-013 | Compare mode provinsi | Dua provinsi ditampilkan sebagai dua seri berbeda |  | Pass/Fail |  |  |
| UAT-014 | Compare mode komoditas | Dua komoditas ditampilkan sebagai dua seri berbeda |  | Pass/Fail |  |  |
| UAT-015 | Penanda musiman | Ramadan, Idulfitri, dan Nataru ditampilkan pada garis tren |  | Pass/Fail |  |  |
| UAT-016 | Drill-down Pulau → Provinsi | Klik pulau menampilkan provinsi yang sesuai |  | Pass/Fail |  |  |
| UAT-017 | Empty state kombinasi filter | Tidak ada error; pesan tidak ada data tampil |  | Pass/Fail |  |  |
| UAT-018 | Export CSV | File CSV berhasil diunduh dan dibuka |  | Pass/Fail |  |  |
| UAT-019 | Export Excel `.xlsx` | Workbook berhasil dibuka di Excel atau Google Sheets |  | Pass/Fail |  |  |
| UAT-020 | Format Rupiah | Nilai harga ditampilkan sebagai Rupiah dan mudah dibaca |  | Pass/Fail |  |  |
| UAT-021 | Format persentase | MoM dan YoY ditampilkan dengan satuan persen |  | Pass/Fail |  |  |
| UAT-022 | Kontras dan keterbacaan | Warna status dan teks mudah dibaca |  | Pass/Fail |  |  |
| UAT-023 | Tampilan 1366×768 | Empat panel tetap terstruktur dan dapat dioperasikan |  | Pass/Fail |  |  |
| UAT-024 | Tampilan 1920×1080 | Layout tidak terpotong atau terlalu kosong |  | Pass/Fail |  |  |

## Rekapitulasi

| Metrik | Jumlah |
|---|---|
| Total skenario | 24 |
| Pass |  |
| Fail |  |
| Bug Tinggi terbuka |  |
| Bug Sedang terbuka |  |
| Bug Rendah terbuka |  |
