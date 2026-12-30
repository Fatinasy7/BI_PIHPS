-- ============================================================================
-- 02_validate_dw.sql
-- Validasi Integritas & Kualitas Data Warehouse PostgreSQL 16
-- ============================================================================

-- 1. Ringkasan jumlah baris seluruh tabel Star Schema
--    Target: dim_waktu=747, dim_wilayah=34, dim_komoditas=10,
--            fact_harga_pangan=252365, fact_inflasi_bulanan=11900
SELECT 'dim_waktu' AS nama_tabel, COUNT(*) AS jumlah_baris FROM dim_waktu
UNION ALL
SELECT 'dim_wilayah', COUNT(*) FROM dim_wilayah
UNION ALL
SELECT 'dim_komoditas', COUNT(*) FROM dim_komoditas
UNION ALL
SELECT 'fact_harga_pangan', COUNT(*) FROM fact_harga_pangan
UNION ALL
SELECT 'fact_inflasi_bulanan', COUNT(*) FROM fact_inflasi_bulanan;

-- 2. Cek duplikat composite key (target = 0 baris)
SELECT 'duplikat_fact_harga' AS pemeriksaan, COUNT(*) AS jumlah_duplikat
FROM (
    SELECT waktu_id, wilayah_id, komoditas_id
    FROM fact_harga_pangan
    GROUP BY waktu_id, wilayah_id, komoditas_id
    HAVING COUNT(*) > 1
) t
UNION ALL
SELECT 'duplikat_fact_inflasi', COUNT(*)
FROM (
    SELECT wilayah_id, komoditas_id, periode
    FROM fact_inflasi_bulanan
    GROUP BY wilayah_id, komoditas_id, periode
    HAVING COUNT(*) > 1
) m;

-- 3. Cek harga tidak valid & rentang tanggal (target harga_non_positif = 0)
SELECT
    MIN(w.tanggal) AS tanggal_awal,
    MAX(w.tanggal) AS tanggal_akhir,
    COUNT(DISTINCT w.tanggal) AS jumlah_hari_kerja,
    COUNT(*) FILTER (WHERE f.harga <= 0) AS harga_non_positif,
    MIN(f.harga) AS harga_min,
    MAX(f.harga) AS harga_max
FROM fact_harga_pangan f
JOIN dim_waktu w ON f.waktu_id = w.waktu_id;

-- 4. Cek perbandingan metode deteksi outlier (statis vs Rolling IQR vs Z-Score)
SELECT
    COUNT(*) AS total_observasi,
    COUNT(*) FILTER (WHERE flag_outlier = 'Ya') AS outlier_statis,
    COUNT(*) FILTER (WHERE is_outlier_rolling = 'Ya') AS outlier_rolling_iqr,
    COUNT(*) FILTER (WHERE is_outlier_zscore = 'Ya') AS outlier_zscore,
    COUNT(*) FILTER (WHERE perubahan_harian_pct IS NULL) AS null_perubahan_harian
FROM fact_harga_pangan;

-- 5. Rekonsiliasi rata-rata harian vs tabel inflasi bulanan (sampel deviasi terbesar)
WITH agg_harian AS (
    SELECT
        f.wilayah_id,
        f.komoditas_id,
        w.periode,
        ROUND(AVG(f.harga), 0) AS avg_dari_harian,
        COUNT(*) AS hari_dari_harian
    FROM fact_harga_pangan f
    JOIN dim_waktu w ON f.waktu_id = w.waktu_id
    GROUP BY f.wilayah_id, f.komoditas_id, w.periode
)
SELECT
    wil.nama_provinsi,
    k.nama_komoditas,
    m.periode,
    m.harga_rata2 AS avg_tabel_bulanan,
    h.avg_dari_harian,
    ABS(m.harga_rata2 - h.avg_dari_harian) AS selisih_rp,
    m.jumlah_hari,
    h.hari_dari_harian
FROM fact_inflasi_bulanan m
JOIN agg_harian h
  ON m.wilayah_id = h.wilayah_id
 AND m.komoditas_id = h.komoditas_id
 AND m.periode = h.periode
JOIN dim_wilayah wil ON m.wilayah_id = wil.wilayah_id
JOIN dim_komoditas k ON m.komoditas_id = k.komoditas_id
WHERE ABS(m.harga_rata2 - h.avg_dari_harian) > 1
   OR m.jumlah_hari <> h.hari_dari_harian
ORDER BY selisih_rp DESC
LIMIT 10;

-- 6. Cek kelengkapan 34 provinsi & 10 komoditas
SELECT k.kelompok_komoditas, k.nama_komoditas, COUNT(*) AS jumlah_baris
FROM fact_harga_pangan f
JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
GROUP BY k.kelompok_komoditas, k.nama_komoditas
ORDER BY k.kelompok_komoditas, k.nama_komoditas;
