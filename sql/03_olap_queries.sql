-- ============================================================================
-- 03_olap_queries.sql
-- Demonstrasi Operasi OLAP — BI PIHPS (PostgreSQL 16)
-- Mencakup: SLICE, DICE, ROLL-UP, DRILL-DOWN, dan PIVOT
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. SLICE — Memotong kubus data pada 1 dimensi tertentu (misal: Cabai Rawit)
-- ----------------------------------------------------------------------------
SELECT
    w.periode,
    wil.nama_provinsi,
    ROUND(AVG(f.harga), 0) AS harga_rata2,
    MAX(f.harga) AS harga_max,
    COUNT(*) FILTER (WHERE f.is_outlier_rolling = 'Ya') AS jumlah_outlier_rolling
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id
JOIN dim_wilayah wil ON f.wilayah_id = wil.wilayah_id
JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
WHERE k.nama_komoditas = 'Cabai Rawit'
GROUP BY w.periode, wil.nama_provinsi
ORDER BY w.periode, harga_rata2 DESC;

-- ----------------------------------------------------------------------------
-- 2. DICE — Menyaring sub-kubus pada beberapa dimensi sekaligus
--    (Pulau Jawa & Bali x Kelompok Pangan pokok x Q1 2025)
-- ----------------------------------------------------------------------------
SELECT
    wil.pulau,
    wil.nama_provinsi,
    k.nama_komoditas,
    ROUND(AVG(f.harga), 0) AS harga_rata2,
    ROUND(AVG(f.perubahan_harian_pct), 2) AS rata2_perubahan_harian_pct
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id
JOIN dim_wilayah wil ON f.wilayah_id = wil.wilayah_id
JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
WHERE wil.pulau IN ('Jawa', 'Bali & Nusa Tenggara')
  AND k.kelompok_komoditas = 'Pangan pokok'
  AND w.tahun = 2025
  AND w.kuartal = 'Q1'
GROUP BY wil.pulau, wil.nama_provinsi, k.nama_komoditas
ORDER BY wil.pulau, wil.nama_provinsi, k.nama_komoditas;

-- ----------------------------------------------------------------------------
-- 3. ROLL-UP — Agregasi bertingkat dari detail ke ringkasan
--    (3A. Hirarki Waktu: Tahun -> Kuartal -> Total Nasional)
-- ----------------------------------------------------------------------------
SELECT
    COALESCE(w.tahun::text, 'TOTAL') AS tahun,
    COALESCE(w.kuartal, 'SEMUA KUARTAL') AS kuartal,
    ROUND(AVG(f.harga), 0) AS harga_rata2_nasional,
    COUNT(*) AS jumlah_observasi
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id
GROUP BY ROLLUP (w.tahun, w.kuartal)
ORDER BY w.tahun NULLS LAST, w.kuartal NULLS LAST;

--    (3B. Hirarki Wilayah: Pulau -> Provinsi -> Total Nasional)
SELECT
    COALESCE(wil.pulau, 'NASIONAL') AS pulau,
    COALESCE(wil.nama_provinsi, 'SEMUA PROVINSI') AS provinsi,
    ROUND(AVG(f.harga), 0) AS harga_rata2,
    COUNT(*) FILTER (WHERE f.flag_outlier = 'Ya') AS outlier_statis
FROM fact_harga_pangan f
JOIN dim_wilayah wil ON f.wilayah_id = wil.wilayah_id
GROUP BY ROLLUP (wil.pulau, wil.nama_provinsi)
ORDER BY wil.pulau NULLS LAST, wil.nama_provinsi NULLS LAST;

-- ----------------------------------------------------------------------------
-- 4. DRILL-DOWN — Menelusuri dari Pulau -> Provinsi -> Harian (contoh: Maluku Utara)
-- ----------------------------------------------------------------------------
SELECT
    w.tanggal,
    k.nama_komoditas,
    f.harga,
    f.perubahan_harian_pct,
    f.upper_bound_rolling,
    f.flag_outlier,
    f.is_outlier_rolling
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id
JOIN dim_wilayah wil ON f.wilayah_id = wil.wilayah_id
JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
WHERE wil.pulau = 'Maluku & Papua'
  AND wil.nama_provinsi = 'Maluku Utara'
  AND k.nama_komoditas = 'Cabai Rawit'
  AND w.periode = '2025-03'
ORDER BY w.tanggal;

-- ----------------------------------------------------------------------------
-- 5. PIVOT — Matriks perbandingan harga rata-rata antar kelompok & tahun
-- ----------------------------------------------------------------------------
SELECT
    k.kelompok_komoditas,
    k.nama_komoditas,
    ROUND(AVG(f.harga) FILTER (WHERE w.tahun = 2024), 0) AS rata2_2024,
    ROUND(AVG(f.harga) FILTER (WHERE w.tahun = 2025), 0) AS rata2_2025,
    ROUND(AVG(f.harga) FILTER (WHERE w.tahun = 2026), 0) AS rata2_2026,
    ROUND(
        (
            (AVG(f.harga) FILTER (WHERE w.tahun = 2026)
             / NULLIF(AVG(f.harga) FILTER (WHERE w.tahun = 2024), 0)) - 1
        ) * 100,
        2
    ) AS perubahan_2024_2026_pct
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id
JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
GROUP BY k.kelompok_komoditas, k.nama_komoditas
ORDER BY k.kelompok_komoditas, perubahan_2024_2026_pct DESC;

-- ----------------------------------------------------------------------------
-- 6. PIVOT — Rata-rata inflasi MoM (%) per Pulau dan Kuartal tahun 2025
-- ----------------------------------------------------------------------------
SELECT
    wil.pulau,
    ROUND(AVG(m.inflasi_mom_pct) FILTER (WHERE m.periode BETWEEN '2025-01' AND '2025-03'), 2) AS q1_2025,
    ROUND(AVG(m.inflasi_mom_pct) FILTER (WHERE m.periode BETWEEN '2025-04' AND '2025-06'), 2) AS q2_2025,
    ROUND(AVG(m.inflasi_mom_pct) FILTER (WHERE m.periode BETWEEN '2025-07' AND '2025-09'), 2) AS q3_2025,
    ROUND(AVG(m.inflasi_mom_pct) FILTER (WHERE m.periode BETWEEN '2025-10' AND '2025-12'), 2) AS q4_2025
FROM fact_inflasi_bulanan m
JOIN dim_wilayah wil ON m.wilayah_id = wil.wilayah_id
GROUP BY wil.pulau
ORDER BY wil.pulau;
