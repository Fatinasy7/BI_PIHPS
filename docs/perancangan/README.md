# Dokumen Perancangan BI

## Dokumen Utama yang Sudah Tersedia

- `Perancangan_BI_PIHPS_kelompok7.docx`

Dokumen ini memuat:

- Tujuan model BI dengan pendekatan CRISP-DM dan Data Warehouse Kimball.
- Klasterisasi kerentanan wilayah menggunakan K-Means.
- Deteksi anomali spasial dan temporal menggunakan IQR.
- Analisis tren dan pola musiman.
- Arsitektur 5 lapis dari source hingga presentation/dashboard.
- Alur cleansing, deduplikasi, missing values, sinkronisasi granularitas, dan outlier.

## Dokumen Pendukung yang Masih Perlu Ditambah

- Diagram arsitektur visual berformat PNG/PDF.
- ERD/Star Schema visual.
- Diagram alur ETL.
- Spesifikasi KPI dan acceptance criteria dashboard.
- Daftar event musiman Ramadan, Idulfitri, dan Nataru beserta tanggal pasti.

## Ringkasan Rancangan

- Sumber: `pihps_harian_rapi.csv` dan `pihps_inflasi_bulanan_rapi.csv`.
- Penyimpanan: PostgreSQL 16 dengan Star Schema.
- Dimensi: `dim_waktu`, `dim_wilayah`, `dim_komoditas`.
- Fakta: `fact_harga_pangan`.
- Analitik: K-Means dan tujuh operasi OLAP.
- Dashboard: filter global, KPI lonjakan/disparitas/inflasi, tren, peta, dan klaster.

Penamaan tabel dan kolom harus mengikuti [kontrak data](../01_kontrak_data.md).

Calon marker musiman dari aplikasi yang perlu diverifikasi ada pada
[daftar event musiman](event_musiman.md).
