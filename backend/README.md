# Backend REST API (FastAPI) — BI PIHPS

Backend ini melayani seluruh kebutuhan data Dashboard BI PIHPS (Kelompok 7):
- Terhubung otomatis ke **PostgreSQL 16** jika `.env` terisi dan database aktif.
- **Fallback otomatis ke CSV lokal** (`etl/output/pihps_harian_enriched.csv` atau `pihps_harian_rapi.csv` + `pihps_inflasi_bulanan_rapi.csv`) jika PostgreSQL sedang offline — aman untuk demo UAS.

## Menjalankan Server

```bash
pip install -r requirements.txt
uvicorn backend.app:app --reload --port 8000
```

Buka dokumentasi interaktif Swagger di: `http://127.0.0.1:8000/docs`

## Backup Demo Offline dan Smoke Test

Siapkan dataset fallback lokal terlebih dahulu: `etl/output/pihps_harian_enriched.csv`
dan `pihps_inflasi_bulanan_rapi.csv` di root repositori. CSV harian berukuran besar
diabaikan Git; laporan kualitas JSON tetap disimpan.

```bash
python -m backend.generate_backup_json
python -m pytest -q tests/test_api_smoke.py
```

Generator membuat `dashboard/pihps_backup_data.json` dan
`dashboard/pihps_backup_data.js` dari endpoint API dalam mode lokal.

## Daftar Endpoint

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Status server, sumber aktif (`postgres` / `local_csv`), jumlah baris & tanggal terakhir |
| `GET` | `/api/filters` | Rentang tanggal, daftar kelompok, komoditas, pulau, provinsi & penanda musiman |
| `GET` | `/api/kpi` | Rata-rata harga, lonjakan harian maks, disparitas K02, inflasi MoM/YoY K03, jumlah outlier |
| `GET` | `/api/trend` | Deret waktu `daily`/`monthly`/`quarterly`, batas Rolling IQR, outlier & event musiman |
| `GET` | `/api/disparity` | Agregasi per 34 provinsi untuk peta choropleth & ranking bar chart |
| `GET` | `/api/clusters` | Hasil klasterisasi kerentanan K-Means (`Tinggi`/`Sedang`/`Aman`) & ringkasan EWS |
| `GET` | `/api/pivot` | Agregasi multidimensi (`pulau`/`provinsi`/`kelompok`/`komoditas`) |
| `GET` | `/api/export?format=csv\|xlsx` | Unduh data sesuai filter aktif dalam format CSV atau Excel (`.xlsx`) asli |

## Contoh Variabel Lingkungan (`.env`)

- `USE_POSTGRES=true` (ubah ke `false` untuk memaksa mode CSV lokal)
- `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
- `CORS_ALLOW_ORIGINS=*` (sesuaikan domain frontend jika diperlukan)
