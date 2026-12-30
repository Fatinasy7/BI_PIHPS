# Kontrak Data dan Kontrak API

Dokumen ini menjadi acuan penamaan agar implementasi SQL, API, JSON, dan dashboard tetap konsisten.

## Penamaan Utama

| Komponen | Nama Resmi | Catatan |
|---|---|---|
| Tabel wilayah | `dim_wilayah` | Jangan gunakan `dim_provinsi` sebagai nama tabel |
| Nama provinsi | `nama_provinsi` | Gunakan nama Indonesia yang konsisten |
| Tabel komoditas | `dim_komoditas` |  |
| Kelompok komoditas | `kelompok_komoditas` | Tiga nilai resmi |
| Tabel fakta harga | `fact_harga_pangan` |  |
| Tabel fakta inflasi | `fact_inflasi_bulanan` |  |
| Tabel klaster | `fact_cluster_kerentanan` |  |

## Nama Kelompok Komoditas

1. `Bumbu & hortikultura`
2. `Pangan pokok`
3. `Protein hewani`

## Nama Format

- Tanggal harian: `YYYY-MM-DD`
- Periode bulanan: `YYYY-MM`
- Kuartal: `Q1`, `Q2`, `Q3`, `Q4`
- Mata uang: Rupiah, tanpa desimal pada KPI ringkasan
- Persentase: nilai numerik dan satuan `%` pada UI

## Kontrak Kolom Kunci

### `dim_waktu`

`waktu_id`, `tanggal`, `tahun`, `kuartal`, `bulan`, `nama_bulan`, `periode`, `minggu_ke`, `hari`, `label_musiman`

### `dim_wilayah`

`wilayah_id`, `nama_provinsi`, `pulau`

### `dim_komoditas`

`komoditas_id`, `nama_komoditas`, `kelompok_komoditas`

### `fact_harga_pangan`

`fact_id`, `waktu_id`, `wilayah_id`, `komoditas_id`, `harga`, `perubahan_harian_pct`,
`flag_outlier`, `upper_bound_rolling`, `lower_bound_rolling`, `is_outlier_rolling`,
`z_score`, `is_outlier_zscore`

### `fact_cluster_kerentanan`

`provinsi`, `pulau`, `harga_rata2`, `volatilitas_harian`, `outlier_statis`,
`outlier_rolling`, `inflasi_mom_rata2`, `inflasi_yoy_rata2`,
`skor_kerentanan`, `cluster_id`, `cluster_label`

## Kontrak Klaster

Nilai `cluster_label` hanya boleh:

- `Tinggi`
- `Sedang`
- `Aman`

Urutan visual yang disepakati: `Tinggi -> Sedang -> Aman`.

## Kontrak Endpoint

| Endpoint | Parameter Utama | Keluaran |
|---|---|---|
| `/api/filters` | Tidak wajib | Rentang tanggal dan daftar filter |
| `/api/kpi` | `start_date`, `end_date`, `kelompok`, `komoditas`, `provinsi`, `pulau` | KPI utama |
| `/api/trend` | Filter di atas + `granularity`, `outlier_method` | Deret tren dan batas outlier |
| `/api/disparity` | Filter di atas | Agregasi per provinsi |
| `/api/clusters` | `label` opsional | Ringkasan dan daftar provinsi |
| `/api/pivot` | `group_by` + filter di atas | Data tabel pivot |
| `/api/export` | Filter di atas + `format` | CSV atau XLSX |

Nilai `format` hanya `csv` atau `xlsx`.

## Kontrak Filter Kosong

- Filter pilihan yang kosong berarti `Semua`.
- Kombinasi filter tanpa data tidak boleh menghasilkan exception atau halaman kosong tanpa pesan.
- API harus mengembalikan JSON yang aman dan status HTTP yang sesuai.

## Bukti Kesesuaian Implementasi

Status implementasi saat ini:

- Kontrak dimensi dan fakta tercermin pada `sql/01_create_star_schema.sql`.
- Kontrak transformasi dan foreign key tercermin pada `etl/load_to_postgres.py`.
- Kontrak endpoint tercermin pada `backend/app.py`.
- Kontrak tampilan dan filter tercermin pada `dashboard/app.js`.
- Kontrak nama klaster `Tinggi/Sedang/Aman` harus dipertahankan di SQL, API, JSON, dan UI.

## Persetujuan Kontrak

| Anggota | Peran | Menyetujui | Tanggal |
|---|---|---|---|
| Caryksha Aulia Putri | Bisnis dan UAT |  |  |
| Fatin Asyifa Nurrizky JenPutri | ETL dan kualitas data |  |  |
| Fito Zulhian Jabatami | Data Warehouse dan analitik |  |  |
