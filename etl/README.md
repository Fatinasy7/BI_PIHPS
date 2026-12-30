# ETL & Data Quality Pipeline — BI PIHPS (Kelompok 7)

Folder ini berisi skrip ETL lanjutan untuk proyek BI PIHPS tanpa mengubah file sumber asli (`pihps_harian_rapi.csv`, `pihps_inflasi_bulanan_rapi.csv`, `pihps_gabungan_rapi.xlsx`).

## 1. Instalasi Dependency

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## 2. Jalankan Pengayaan Rolling IQR, Z-Score & Audit Kualitas Data

```bash
python etl/enrich_and_audit.py
```

Output yang dihasilkan di `etl/output/`:
- `pihps_harian_enriched.csv` (tambahan kolom `upper_bound_rolling`, `lower_bound_rolling`, `is_outlier_rolling`, `z_score`, `is_outlier_zscore`)
- `pihps_inflasi_bulanan_clean.csv` (dataset bulanan setelah penghapusan duplikat composite key)
- `laporan_kualitas_data.json` (audit duplikat, null, penyebab null `perubahan_harian_pct`, dan perbandingan outlier statis vs rolling)

Pipeline menghapus duplikat berdasarkan `(tanggal, provinsi, komoditas)` untuk data harian
dan `(periode, provinsi, komoditas)` untuk data bulanan, mempertahankan baris pertama
sesuai urutan sumber. File sumber tidak diubah. Kebijakan missing values adalah tidak
melakukan imputasi; null dipertahankan dan dicatat di laporan kualitas.

Parameter opsional: `--window 30 --min-periods 10 --z-threshold 3.0`.

## 3. Uji Transformasi & Pemetaan Star Schema (Dry-Run)

```bash
python etl/load_to_postgres.py --dry-run
```

## 4. Load Idempoten ke PostgreSQL 16

1. Salin `.env.example` menjadi `.env` dan sesuaikan kredensial PostgreSQL 16:
   ```bash
   cp .env.example .env
   ```
2. Pastikan database target (misal `bi_pihps`) sudah dibuat di PostgreSQL 16.
3. Jalankan loader:
   ```bash
   python etl/load_to_postgres.py
   ```
   Skrip otomatis membuat tabel dimensi & fakta jika belum ada, melakukan upsert dimensi,
   serta truncate-reload fakta dalam satu transaksi atomik sehingga aman dijalankan berulang
   kali. Jalankan pipeline pada langkah 2 lebih dahulu agar file bulanan bersih tersedia.
