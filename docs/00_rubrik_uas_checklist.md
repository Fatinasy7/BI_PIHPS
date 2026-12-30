# Checklist Rubrik dan Instruksi UAS

Status:

- [ ] Instruksi UAS dosen tersedia
- [ ] Rubrik penilaian tersedia
- [x] Proposal UTS tersedia
- [x] Perancangan BI tersedia sebagai file terpisah
- [ ] Semua fitur wajib dipetakan ke bukti pengerjaan

## Dokumen Sumber

| Jenis Dokumen | Nama File | Versi/Tanggal | Status |
|---|---|---|---|
| Rubrik UAS |  |  | Belum tersedia di folder `docs/` |
| Instruksi UAS |  |  | Belum tersedia di folder `docs/` |
| Proposal UTS | `Proposal_UTS_Business_Intelligence_Kelompok7.docx` | Dicantumkan sebagai Proposal UTS semester ganjil 2026/2027 | Ada |
| Perancangan BI | `Perancangan_BI_PIHPS_kelompok7.docx` | Dicantumkan sebagai Dokumen Perancangan Model Business Intelligence Kelompok 7 | Ada |

## Pemetaan Fitur Wajib

| No | Fitur/Evidensi | Status | Bukti yang Diperlukan | PIC |
|---|---|---|---|---|
| 1 | Sumber data harian dan bulanan PIHPS | Ada | Bukti 252.365 baris harian dan 11.900 baris bulanan | Fatin |
| 2 | ETL harian dan bulanan | Implementasi dan audit dijalankan | Script, output bersih, laporan kualitas | Fatin |
| 3 | Data cleaning dan missing values | Sebagian; no-imputation disepakati | Laporan jumlah null dan alasan tidak imputasi | Fatin |
| 4 | Rolling IQR dan Z-Score | Ada | Output CSV dan JSON | Fatin |
| 5 | PostgreSQL 16 Star Schema | Ada sebagian | DDL, ERD, bukti load live | Fito |
| 6 | Operasi OLAP | Ada | Query dan screenshot hasil | Fito/Caryksha |
| 7 | K-Means 34 provinsi | Ada implementasi fallback | Elbow, Silhouette, centroid, rekomendasi | Fito/Caryksha |
| 8 | REST API | Ada | Swagger dan smoke test | Fito |
| 9 | Dashboard interaktif 4 panel | Ada | Screenshot/rekaman demo | Semua |
| 10 | Peta choropleth 34 provinsi | Ada sebagian | Bukti pencocokan semua provinsi | Fatin/Fito |
| 11 | Export CSV/Excel | Ada API | File hasil dan bukti buka | Fatin |
| 12 | UAT dashboard | Belum | Tabel, screenshot, bug fixing | Caryksha |
| 13 | Backup demo offline | Ada | File JSON/JS dan bukti uji | Fatin |
| 14 | Laporan akhir UAS | Belum | Bab, gambar, tabel, daftar pustaka | Semua |
| 15 | Slide dan live demo | Belum | 12–15 slide dan skenario 5 menit | Semua |

## Baseline dari Proposal UTS

| Elemen Proposal UTS | Baseline yang Sudah Disepakati |
|---|---|
| Sumber data | PIHPS Bank Indonesia periode 1 Januari 2024–10 November 2026 |
| Volume harian | 252.365 baris |
| Volume bulanan | 11.900 baris |
| Granularitas fakta | Harian per provinsi per komoditas |
| Komoditas | 10 komoditas pangan strategis |
| Pengguna utama | TPID, analis ekonomi publik, dan pengelola logistik pangan |
| Arsitektur | Python/Pandas, PostgreSQL 16 ROLAP, Star Schema |
| Analitik | Slicing, dicing, roll-up, drill-down, pivot, K-Means |
| KPI awal | Rata-rata harga, perubahan harian, disparitas antarprovinsi, inflasi MoM/YoY |
| Kualitas data | Bebas duplikasi composite key dan penandaan outlier |

## Baseline dari Dokumen Perancangan BI

| Elemen Perancangan | Isi yang Sudah Ditentukan |
|---|---|
| Pendekatan analitik | CRISP-DM untuk data mining terintegrasi dengan arsitektur Data Warehouse Kimball |
| Tujuan klasterisasi | Mengelompokkan provinsi berdasarkan fluktuasi harga, disparitas, inflasi MoM/YoY |
| Status klaster awal | Rentan Tinggi, Sedang, dan Aman |
| Deteksi anomali | IQR pada harga dan perubahan harian; early warning system |
| Analisis musiman | Tren harian, bulanan, dan kuartalan untuk pola hari besar keagamaan atau musim panen |
| Arsitektur | Source, Staging & ETL, Data Warehouse, Analitik & OLAP, Presentation |
| Star Schema | `dim_waktu`, `dim_wilayah`, `dim_komoditas`, `fact_harga_pangan` |
| Operasi OLAP | Cube, Slicing, Dicing, Roll Up, Drill Down, Pivoting, Exporting |
| Dashboard | Global filter, KPI lonjakan/disparitas/inflasi, tren, peta, dan tabel klaster |
| Proses ETL | Validasi struktur, deduplikasi, missing values, outlier IQR, sinkronisasi bulanan |

Aturan cleaning yang dirancang pada dokumen:

- Tanggal dinormalisasi ke format `YYYY-MM-DD`.
- Harga harus bernilai positif.
- Duplikasi dibuang berdasarkan composite key tanggal, provinsi, dan komoditas.
- Missing harga ditangani menggunakan interpolasi linear atau moving average.
- Outlier IQR menggunakan:
  - Batas bawah = Q1 − 1.5 × IQR.
  - Batas atas = Q3 + 1.5 × IQR.
- Data harian diselaraskan ke format bulanan sebelum pencocokan inflasi MoM/YoY.

Konsistensi terhadap implementasi saat ini:

- Implementasi telah melanjutkan rancangan IQR dengan Rolling IQR dan Z-Score.
- Implementasi dashboard menggunakan antarmuka web dashboard, bukan Power BI/Superset, tetapi konsep 4 panel tetap memenuhi tujuan perancangan.
- Implementasi menambahkan REST API sebagai lapisan presentasi/data live.
- Dokumen perancangan masih menjadi baseline, bukan bukti bahwa semua item sudah diuji atau termuat ke PostgreSQL.

Konsistensi aktual yang perlu dicatat:

- Jangkauan data aktual di laporan kualitas adalah 1 Januari 2024–10 November 2026.
- Grain yang digunakan tetap kombinasi `tanggal + provinsi + komoditas`.
- Implementasi saat ini menambahkan Rolling IQR dan Z-Score sebagai peningkatan terhadap rencana IQR awal.
- Forecasting termasuk eksklusi proposal UTS dan hanya diperlakukan sebagai nilai tambah Fase 2.

## Matriks Gap UAS

| Prioritas | Gap yang Harus Ditutup | Bukti Selesai | PIC |
|---|---|---|---|
| Tinggi | Bukti load PostgreSQL live | Hasil DDL/load dan row count | Fito |
| Tinggi | Rekonsiliasi angka dashboard vs SQL | Minimal 5 skenario dan hasil query | Fatin/Fito |
| Tinggi | K-Means Elbow/Silhouette | Grafik, tabel centroid, dan rekomendasi TPID | Fito/Caryksha |
| Tinggi | UAT lengkap | Tabel Pass/Fail dan screenshot | Caryksha |
| Sedang | Peta 34 provinsi 100% cocok | Hasil nama/kode provinsi dan screenshot | Fatin |
| Sedang | Pembuktian cleaning/duplicate/null | Perbandingan sebelum-sesudah dan log | Fatin |
| Sedang | Dokumentasi hasil OLAP | Screenshot dan interpretasi bisnis | Fito/Caryksha |
| Rendah/Opsional | Forecasting | Hasil MAE/RMSE/MAPE jika dikerjakan | Fito |

## Progress Fase 1 yang Sudah Diverifikasi

Validasi pipeline dijalankan pada 31 Desember 2026:

| Pemeriksaan | Hasil |
|---|---|
| Dataset harian masuk/keluar | 252.365 / 252.365 baris |
| Dataset bulanan masuk/keluar | 11.900 / 11.900 baris |
| Duplikat composite key harian/bulanan | 0 / 0; pipeline kini menghapus duplikat jika ditemukan |
| Harga harian null / non-positif | 0 / 0 |
| Null `perubahan_harian_pct` | 1.699; dipertahankan, tidak diimputasi |
| Null inflasi bulanan MoM / YoY | 340 / 4.080; dipertahankan, tidak diimputasi |
| Rolling IQR / Z-Score | 21.729 / 6.487 penanda outlier |
| Loader PostgreSQL dry-run | Berhasil; 747 waktu, 34 wilayah, 10 komoditas, 252.365 fakta harian, 11.900 fakta bulanan; 0 FK null |
| Uji otomatis | 5 passed |

Artefak hasil:

- `etl/output/pihps_harian_enriched.csv`
- `etl/output/pihps_inflasi_bulanan_clean.csv`
- `etl/output/laporan_kualitas_data.json`

Masih terbuka pada Fase 1:

- Load aktual dan validasi ke server PostgreSQL 16 belum dibuktikan.
- Event musiman dan tanggalnya masih perlu divalidasi Caryksha; calon tanggal ada di [daftar event musiman](perancangan/event_musiman.md).
- `label_musiman` belum diisi ke `dim_waktu`.
- `kode_provinsi` dan `region` belum dipetakan pada `dim_wilayah`.
- Spesifikasi bisnis/acceptance criteria dan bukti laporan ETL UAS perlu finalisasi.

## Kriteria Selesai Fase 0

- [ ] Rubrik UAS dicocokkan terhadap implementasi.
- [ ] Proposal UTS dijadikan referensi.
- [x] Perancangan BI tersedia sebagai dokumen terpisah.
- [ ] Tidak ada fitur wajib yang hilang dari perencanaan.
- [x] Kontrak nama tabel, kolom, JSON, dan API disepakati.
- [x] Jadwal check-in dan mekanisme bug/UAT disepakati.
