"""Loader idempoten dataset PIHPS ke Star Schema PostgreSQL 16.

Mendukung mode ``--dry-run`` agar transformasi dan validasi foreign key dapat
diuji tanpa membutuhkan server PostgreSQL aktif.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any

import pandas as pd

LOGGER = logging.getLogger("pihps_etl.load_to_postgres")

NAMA_HARI_ID = {
    0: "Senin",
    1: "Selasa",
    2: "Rabu",
    3: "Kamis",
    4: "Jumat",
    5: "Sabtu",
    6: "Minggu",
}

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS dim_waktu (
    waktu_id SERIAL PRIMARY KEY,
    tanggal DATE UNIQUE NOT NULL,
    tahun SMALLINT NOT NULL,
    kuartal VARCHAR(2) NOT NULL,
    bulan SMALLINT NOT NULL,
    nama_bulan VARCHAR(20) NOT NULL,
    periode VARCHAR(7) NOT NULL,
    minggu_ke SMALLINT NOT NULL,
    hari VARCHAR(10) NOT NULL,
    label_musiman VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS dim_wilayah (
    wilayah_id SERIAL PRIMARY KEY,
    nama_provinsi VARCHAR(100) UNIQUE NOT NULL,
    pulau VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_komoditas (
    komoditas_id SERIAL PRIMARY KEY,
    nama_komoditas VARCHAR(100) UNIQUE NOT NULL,
    kelompok_komoditas VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_harga_pangan (
    fact_id BIGSERIAL PRIMARY KEY,
    waktu_id INTEGER NOT NULL REFERENCES dim_waktu(waktu_id),
    wilayah_id INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_id),
    komoditas_id INTEGER NOT NULL REFERENCES dim_komoditas(komoditas_id),
    harga NUMERIC(12, 2) NOT NULL,
    perubahan_harian_pct NUMERIC(8, 2),
    flag_outlier VARCHAR(10) NOT NULL,
    upper_bound_rolling NUMERIC(12, 2),
    lower_bound_rolling NUMERIC(12, 2),
    is_outlier_rolling VARCHAR(10) NOT NULL,
    z_score NUMERIC(10, 4),
    is_outlier_zscore VARCHAR(10) NOT NULL,
    UNIQUE (waktu_id, wilayah_id, komoditas_id)
);

CREATE TABLE IF NOT EXISTS fact_inflasi_bulanan (
    inflasi_id BIGSERIAL PRIMARY KEY,
    wilayah_id INTEGER NOT NULL REFERENCES dim_wilayah(wilayah_id),
    komoditas_id INTEGER NOT NULL REFERENCES dim_komoditas(komoditas_id),
    periode VARCHAR(7) NOT NULL,
    harga_rata2 NUMERIC(12, 2) NOT NULL,
    harga_min NUMERIC(12, 2) NOT NULL,
    harga_max NUMERIC(12, 2) NOT NULL,
    jumlah_hari SMALLINT NOT NULL,
    inflasi_mom_pct NUMERIC(8, 2),
    inflasi_yoy_pct NUMERIC(8, 2),
    UNIQUE (wilayah_id, komoditas_id, periode)
);

CREATE INDEX IF NOT EXISTS idx_fact_harga_waktu ON fact_harga_pangan(waktu_id);
CREATE INDEX IF NOT EXISTS idx_fact_harga_wilayah ON fact_harga_pangan(wilayah_id);
CREATE INDEX IF NOT EXISTS idx_fact_harga_komoditas ON fact_harga_pangan(komoditas_id);
CREATE INDEX IF NOT EXISTS idx_fact_inflasi_periode ON fact_inflasi_bulanan(periode);
"""


def configure_logging(verbose: bool = False) -> None:
    """Mengatur format logging terminal."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def build_dimensions(daily: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Membangun tabel dimensi Star Schema dari data harian enriched."""
    dt = pd.to_datetime(daily["tanggal"], errors="raise")
    dim_waktu = (
        daily[["tanggal", "tahun", "kuartal", "bulan", "nama_bulan", "periode"]]
        .assign(
            minggu_ke=dt.dt.isocalendar().week.astype(int),
            hari=dt.dt.dayofweek.map(NAMA_HARI_ID),
            label_musiman=None,
        )
        .drop_duplicates(subset=["tanggal"])
        .sort_values("tanggal")
        .reset_index(drop=True)
    )

    dim_wilayah = (
        daily[["provinsi", "pulau"]]
        .rename(columns={"provinsi": "nama_provinsi"})
        .drop_duplicates(subset=["nama_provinsi"])
        .sort_values(["pulau", "nama_provinsi"])
        .reset_index(drop=True)
    )

    dim_komoditas = (
        daily[["komoditas", "kelompok"]]
        .rename(columns={"komoditas": "nama_komoditas", "kelompok": "kelompok_komoditas"})
        .drop_duplicates(subset=["nama_komoditas"])
        .sort_values(["kelompok_komoditas", "nama_komoditas"])
        .reset_index(drop=True)
    )

    return {
        "dim_waktu": dim_waktu,
        "dim_wilayah": dim_wilayah,
        "dim_komoditas": dim_komoditas,
    }


def validate_fact_sources(daily: pd.DataFrame, monthly: pd.DataFrame) -> None:
    """Memastikan kolom hasil enrichment tersedia sebelum pemetaan fakta."""
    required_daily = [
        "tanggal",
        "komoditas",
        "provinsi",
        "harga",
        "perubahan_harian_pct",
        "flag_outlier",
        "upper_bound_rolling",
        "lower_bound_rolling",
        "is_outlier_rolling",
        "z_score",
        "is_outlier_zscore",
    ]
    required_monthly = [
        "komoditas",
        "provinsi",
        "periode",
        "harga_rata2",
        "harga_min",
        "harga_max",
        "jumlah_hari",
        "inflasi_mom_pct",
        "inflasi_yoy_pct",
    ]
    missing_d = [c for c in required_daily if c not in daily.columns]
    missing_m = [c for c in required_monthly if c not in monthly.columns]
    if missing_d:
        raise ValueError(
            f"Kolom wajib hilang di file harian enriched: {missing_d}. "
            "Jalankan etl/enrich_and_audit.py terlebih dahulu."
        )
    if missing_m:
        raise ValueError(f"Kolom wajib hilang di file inflasi bulanan: {missing_m}.")


def map_facts_with_ids(
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    waktu_map: dict[str, int],
    wilayah_map: dict[str, int],
    komoditas_map: dict[str, int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Memetakan natural key CSV menjadi surrogate foreign key Star Schema."""
    fact_daily = pd.DataFrame(
        {
            "waktu_id": daily["tanggal"].astype(str).map(waktu_map),
            "wilayah_id": daily["provinsi"].map(wilayah_map),
            "komoditas_id": daily["komoditas"].map(komoditas_map),
            "harga": daily["harga"],
            "perubahan_harian_pct": daily["perubahan_harian_pct"],
            "flag_outlier": daily["flag_outlier"],
            "upper_bound_rolling": daily["upper_bound_rolling"],
            "lower_bound_rolling": daily["lower_bound_rolling"],
            "is_outlier_rolling": daily["is_outlier_rolling"],
            "z_score": daily["z_score"],
            "is_outlier_zscore": daily["is_outlier_zscore"],
        }
    )

    fact_monthly = pd.DataFrame(
        {
            "wilayah_id": monthly["provinsi"].map(wilayah_map),
            "komoditas_id": monthly["komoditas"].map(komoditas_map),
            "periode": monthly["periode"].astype(str),
            "harga_rata2": monthly["harga_rata2"],
            "harga_min": monthly["harga_min"],
            "harga_max": monthly["harga_max"],
            "jumlah_hari": monthly["jumlah_hari"],
            "inflasi_mom_pct": monthly["inflasi_mom_pct"],
            "inflasi_yoy_pct": monthly["inflasi_yoy_pct"],
        }
    )

    for label, frame, fk_cols in [
        ("fact_harga_pangan", fact_daily, ["waktu_id", "wilayah_id", "komoditas_id"]),
        ("fact_inflasi_bulanan", fact_monthly, ["wilayah_id", "komoditas_id"]),
    ]:
        missing_fk = {col: int(frame[col].isna().sum()) for col in fk_cols if frame[col].isna().any()}
        if missing_fk:
            raise ValueError(f"Foreign key tidak cocok pada {label}: {missing_fk}")

    return fact_daily, fact_monthly


def load_env_config() -> dict[str, str]:
    """Membaca konfigurasi koneksi PostgreSQL dari .env / environment."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        LOGGER.warning("python-dotenv tidak terpasang; membaca environment variable langsung.")
    else:
        load_dotenv()

    required = ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD"]
    config = {key: os.getenv(key, "") for key in required}
    missing = [key for key, val in config.items() if not val]
    if missing:
        raise EnvironmentError(
            f"Environment variable PostgreSQL belum lengkap: {missing}. "
            "Salin .env.example menjadi .env lalu isi kredensial Anda."
        )
    return config


def upsert_dimension(conn: Any, table_name: str, df: pd.DataFrame, conflict_col: str) -> None:
    """Memuat tabel dimensi secara idempoten dengan ON CONFLICT DO UPDATE."""
    from sqlalchemy import text

    cols = list(df.columns)
    col_list = ", ".join(cols)
    placeholders = ", ".join(f":{c}" for c in cols)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols if c != conflict_col)
    sql = text(
        f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders}) "
        f"ON CONFLICT ({conflict_col}) DO UPDATE SET {updates}"
    )
    records = df.where(pd.notna(df), None).to_dict(orient="records")
    conn.execute(sql, records)


def load_into_postgres(
    dims: dict[str, pd.DataFrame],
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    chunksize: int = 5000,
) -> dict[str, dict[str, int]]:
    """Menjalankan DDL, upsert dimensi, dan truncate-reload fakta dalam 1 transaksi."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import SQLAlchemyError

    cfg = load_env_config()
    url = (
        f"postgresql+psycopg2://{cfg['PGUSER']}:{cfg['PGPASSWORD']}"
        f"@{cfg['PGHOST']}:{cfg['PGPORT']}/{cfg['PGDATABASE']}"
    )
    LOGGER.info(
        "Menghubungkan ke PostgreSQL %s:%s/%s sebagai %s...",
        cfg["PGHOST"],
        cfg["PGPORT"],
        cfg["PGDATABASE"],
        cfg["PGUSER"],
    )

    try:
        engine = create_engine(url, future=True)
        with engine.begin() as conn:
            conn.execute(text(SCHEMA_DDL))

            upsert_dimension(conn, "dim_waktu", dims["dim_waktu"], "tanggal")
            upsert_dimension(conn, "dim_wilayah", dims["dim_wilayah"], "nama_provinsi")
            upsert_dimension(conn, "dim_komoditas", dims["dim_komoditas"], "nama_komoditas")

            waktu_map = {
                str(row[0]): int(row[1])
                for row in conn.execute(text("SELECT tanggal, waktu_id FROM dim_waktu")).fetchall()
            }
            wilayah_map = {
                str(row[0]): int(row[1])
                for row in conn.execute(text("SELECT nama_provinsi, wilayah_id FROM dim_wilayah")).fetchall()
            }
            komoditas_map = {
                str(row[0]): int(row[1])
                for row in conn.execute(text("SELECT nama_komoditas, komoditas_id FROM dim_komoditas")).fetchall()
            }

            fact_daily, fact_monthly = map_facts_with_ids(
                daily, monthly, waktu_map, wilayah_map, komoditas_map
            )

            # Truncate-reload atomik dalam transaksi agar 100% idempoten
            conn.execute(text("TRUNCATE TABLE fact_harga_pangan, fact_inflasi_bulanan RESTART IDENTITY"))
            fact_daily.to_sql(
                "fact_harga_pangan", conn, if_exists="append", index=False, method="multi", chunksize=chunksize
            )
            fact_monthly.to_sql(
                "fact_inflasi_bulanan", conn, if_exists="append", index=False, method="multi", chunksize=chunksize
            )

            expected = {
                "dim_waktu": len(dims["dim_waktu"]),
                "dim_wilayah": len(dims["dim_wilayah"]),
                "dim_komoditas": len(dims["dim_komoditas"]),
                "fact_harga_pangan": len(fact_daily),
                "fact_inflasi_bulanan": len(fact_monthly),
            }
            validation: dict[str, dict[str, int]] = {}
            for tbl, exp_cnt in expected.items():
                actual_cnt = int(conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one())
                validation[tbl] = {"expected": exp_cnt, "actual": actual_cnt}
                if actual_cnt != exp_cnt:
                    raise RuntimeError(
                        f"Validasi row count gagal pada {tbl}: expected={exp_cnt}, actual={actual_cnt}"
                    )
            return validation
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Gagal terhubung atau memuat data ke PostgreSQL: {exc}. "
            "Periksa status server PostgreSQL 16 dan isi file .env."
        ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Memuat dataset PIHPS enriched ke Star Schema PostgreSQL 16 secara idempoten."
    )
    parser.add_argument(
        "--daily-enriched",
        type=Path,
        default=Path("etl/output/pihps_harian_enriched.csv"),
        help="Path ke file pihps_harian_enriched.csv",
    )
    parser.add_argument(
        "--monthly",
        type=Path,
        default=Path("etl/output/pihps_inflasi_bulanan_clean.csv"),
        help="Path ke file inflasi bulanan bersih hasil etl/enrich_and_audit.py",
    )
    parser.add_argument("--chunksize", type=int, default=5000, help="Ukuran batch insert (default: 5000)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Uji transformasi dan pemetaan Star Schema tanpa terhubung ke PostgreSQL",
    )
    parser.add_argument("--verbose", action="store_true", help="Tampilkan log debug")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_logging(args.verbose)
    try:
        if not args.daily_enriched.exists():
            raise FileNotFoundError(
                f"File '{args.daily_enriched}' tidak ditemukan. "
                "Jalankan 'python etl/enrich_and_audit.py' terlebih dahulu."
            )
        if not args.monthly.exists():
            raise FileNotFoundError(f"File '{args.monthly}' tidak ditemukan.")

        daily = pd.read_csv(args.daily_enriched, encoding="utf-8-sig")
        monthly = pd.read_csv(args.monthly, encoding="utf-8-sig")
        validate_fact_sources(daily, monthly)
        dims = build_dimensions(daily)

        if args.dry_run:
            waktu_map = {str(t): i + 1 for i, t in enumerate(dims["dim_waktu"]["tanggal"])}
            wilayah_map = {str(p): i + 1 for i, p in enumerate(dims["dim_wilayah"]["nama_provinsi"])}
            komoditas_map = {str(k): i + 1 for i, k in enumerate(dims["dim_komoditas"]["nama_komoditas"])}
            fact_daily, fact_monthly = map_facts_with_ids(
                daily, monthly, waktu_map, wilayah_map, komoditas_map
            )
            LOGGER.info("=== DRY RUN BERHASIL (TANPA KONEKSI DATABASE) ===")
            LOGGER.info("dim_waktu            : %s baris", f"{len(dims['dim_waktu']):,}")
            LOGGER.info("dim_wilayah          : %s baris", f"{len(dims['dim_wilayah']):,}")
            LOGGER.info("dim_komoditas        : %s baris", f"{len(dims['dim_komoditas']):,}")
            LOGGER.info("fact_harga_pangan    : %s baris (0 FK null)", f"{len(fact_daily):,}")
            LOGGER.info("fact_inflasi_bulanan : %s baris (0 FK null)", f"{len(fact_monthly):,}")
            return 0

        validation = load_into_postgres(dims, daily, monthly, chunksize=args.chunksize)
        LOGGER.info("=== LOAD & VALIDASI POSTGRESQL BERHASIL ===")
        for tbl, counts in validation.items():
            LOGGER.info(
                "%-22s: expected=%s | actual=%s (COCOK)",
                tbl,
                f"{counts['expected']:,}",
                f"{counts['actual']:,}",
            )
        return 0
    except Exception as exc:
        LOGGER.error("Proses load_to_postgres gagal: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
