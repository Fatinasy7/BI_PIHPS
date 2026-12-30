-- ============================================================================
-- 01_create_star_schema.sql
-- Data Warehouse Star Schema — BI PIHPS (Bank Indonesia)
-- Target DBMS : PostgreSQL 16
-- Selaras     : etl/load_to_postgres.py & backend/app.py
-- ============================================================================

CREATE TABLE IF NOT EXISTS dim_waktu (
    waktu_id       SERIAL PRIMARY KEY,
    tanggal        DATE UNIQUE NOT NULL,
    tahun          SMALLINT NOT NULL,
    kuartal        VARCHAR(2) NOT NULL,
    bulan          SMALLINT NOT NULL,
    nama_bulan     VARCHAR(20) NOT NULL,
    periode        VARCHAR(7) NOT NULL,      -- Format YYYY-MM
    minggu_ke      SMALLINT NOT NULL,
    hari           VARCHAR(10) NOT NULL,
    label_musiman  VARCHAR(50)               -- Contoh: Ramadan, Idulfitri, Nataru
);

CREATE TABLE IF NOT EXISTS dim_wilayah (
    wilayah_id     SERIAL PRIMARY KEY,
    nama_provinsi  VARCHAR(100) UNIQUE NOT NULL,
    pulau          VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_komoditas (
    komoditas_id        SERIAL PRIMARY KEY,
    nama_komoditas      VARCHAR(100) UNIQUE NOT NULL,
    kelompok_komoditas  VARCHAR(50) NOT NULL  -- Bumbu & hortikultura | Pangan pokok | Protein hewani
);

CREATE TABLE IF NOT EXISTS fact_harga_pangan (
    fact_id               BIGSERIAL PRIMARY KEY,
    waktu_id              INTEGER NOT NULL REFERENCES dim_waktu(waktu_id),
    wilayah_id            INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_id),
    komoditas_id          INTEGER NOT NULL REFERENCES dim_komoditas(komoditas_id),
    harga                 NUMERIC(12, 2) NOT NULL CHECK (harga > 0),
    perubahan_harian_pct  NUMERIC(8, 2),
    flag_outlier          VARCHAR(10) NOT NULL,
    upper_bound_rolling   NUMERIC(12, 2),
    lower_bound_rolling   NUMERIC(12, 2),
    is_outlier_rolling    VARCHAR(10) NOT NULL,
    z_score               NUMERIC(10, 4),
    is_outlier_zscore     VARCHAR(10) NOT NULL,
    CONSTRAINT uq_fact_harga_grain UNIQUE (waktu_id, wilayah_id, komoditas_id)
);

CREATE TABLE IF NOT EXISTS fact_inflasi_bulanan (
    inflasi_id       BIGSERIAL PRIMARY KEY,
    wilayah_id       INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_id),
    komoditas_id     INTEGER NOT NULL REFERENCES dim_komoditas(komoditas_id),
    periode          VARCHAR(7) NOT NULL,
    harga_rata2      NUMERIC(12, 2) NOT NULL CHECK (harga_rata2 > 0),
    harga_min        NUMERIC(12, 2) NOT NULL CHECK (harga_min > 0),
    harga_max        NUMERIC(12, 2) NOT NULL CHECK (harga_max > 0),
    jumlah_hari      SMALLINT NOT NULL CHECK (jumlah_hari > 0),
    inflasi_mom_pct  NUMERIC(8, 2),
    inflasi_yoy_pct  NUMERIC(8, 2),
    CONSTRAINT uq_fact_inflasi_grain UNIQUE (wilayah_id, komoditas_id, periode)
);

-- Tabel hasil K-Means clustering kerentanan wilayah (opsional, otomatis dipakai backend/app.py)
CREATE TABLE IF NOT EXISTS fact_cluster_kerentanan (
    provinsi            VARCHAR(100) PRIMARY KEY REFERENCES dim_wilayah(nama_provinsi),
    pulau               VARCHAR(50) NOT NULL,
    harga_rata2         NUMERIC(12, 2) NOT NULL,
    volatilitas_harian  NUMERIC(10, 4) NOT NULL,
    outlier_statis      INTEGER NOT NULL,
    outlier_rolling     INTEGER NOT NULL,
    inflasi_mom_rata2   NUMERIC(8, 2),
    inflasi_yoy_rata2   NUMERIC(8, 2),
    skor_kerentanan     NUMERIC(6, 2) NOT NULL,
    cluster_id          SMALLINT NOT NULL,
    cluster_label       VARCHAR(20) NOT NULL CHECK (cluster_label IN ('Tinggi', 'Sedang', 'Aman'))
);

-- Index performa kueri analitik & OLAP
CREATE INDEX IF NOT EXISTS idx_fact_harga_waktu     ON fact_harga_pangan(waktu_id);
CREATE INDEX IF NOT EXISTS idx_fact_harga_wilayah   ON fact_harga_pangan(wilayah_id);
CREATE INDEX IF NOT EXISTS idx_fact_harga_komoditas ON fact_harga_pangan(komoditas_id);
CREATE INDEX IF NOT EXISTS idx_fact_inflasi_periode ON fact_inflasi_bulanan(periode);
CREATE INDEX IF NOT EXISTS idx_dim_waktu_periode    ON dim_waktu(periode);
CREATE INDEX IF NOT EXISTS idx_dim_komoditas_kel    ON dim_komoditas(kelompok_komoditas);
CREATE INDEX IF NOT EXISTS idx_dim_wilayah_pulau    ON dim_wilayah(pulau);
