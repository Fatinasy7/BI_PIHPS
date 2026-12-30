"""Backend REST API FastAPI untuk Dashboard BI PIHPS (Kelompok 7).

Mendukung koneksi langsung ke PostgreSQL 16 (Star Schema) dengan fallback
otomatis ke dataset CSV lokal jika PostgreSQL tidak aktif atau belum di-load.
"""

from __future__ import annotations

import io
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
LOGGER = logging.getLogger("bi_pihps.api")

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENRICHED_CSV = Path(
    os.getenv("PIHPS_DAILY_CSV", str(ROOT_DIR / "etl" / "output" / "pihps_harian_enriched.csv"))
)
FALLBACK_DAILY_CSV = ROOT_DIR / "pihps_harian_rapi.csv"
DEFAULT_MONTHLY_CSV = Path(
    os.getenv("PIHPS_MONTHLY_CSV", str(ROOT_DIR / "pihps_inflasi_bulanan_rapi.csv"))
)

# Penanda musiman nasional (bisa diperbarui sesuai daftar resmi Caryksha)
EVENT_MARKERS: list[dict[str, str]] = [
    {"tanggal": "2024-03-11", "label": "Awal Ramadan 2024", "kategori": "Ramadan"},
    {"tanggal": "2024-04-10", "label": "Idulfitri 2024", "kategori": "Idulfitri"},
    {"tanggal": "2024-12-25", "label": "Nataru 2024/2025", "kategori": "Nataru"},
    {"tanggal": "2025-03-01", "label": "Awal Ramadan 2025", "kategori": "Ramadan"},
    {"tanggal": "2025-03-31", "label": "Idulfitri 2025", "kategori": "Idulfitri"},
    {"tanggal": "2025-12-25", "label": "Nataru 2025/2026", "kategori": "Nataru"},
    {"tanggal": "2026-02-18", "label": "Awal Ramadan 2026", "kategori": "Ramadan"},
    {"tanggal": "2026-03-20", "label": "Idulfitri 2026", "kategori": "Idulfitri"},
]

app = FastAPI(
    title="BI PIHPS Analytics API",
    description=(
        "REST API untuk Dashboard Spasial Inflasi & Harga Pangan PIHPS "
        "(Kelompok 7 — PostgreSQL 16 + Fallback CSV Lokal)."
    ),
    version="1.0.0",
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOW_ORIGINS", "*").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _try_load_from_postgres() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None] | None:
    """Mencoba memuat fakta & dimensi dari PostgreSQL 16 jika kredensial tersedia."""
    use_pg = os.getenv("USE_POSTGRES", "true").strip().lower() not in ("false", "0", "no")
    required = ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD"]
    if not use_pg or not all(os.getenv(k) for k in required):
        return None

    try:
        from sqlalchemy import create_engine, text
    except ImportError:
        LOGGER.warning("SQLAlchemy tidak tersedia; fallback ke CSV lokal.")
        return None

    url = (
        f"postgresql+psycopg2://{os.getenv('PGUSER')}:{os.getenv('PGPASSWORD')}"
        f"@{os.getenv('PGHOST')}:{os.getenv('PGPORT')}/{os.getenv('PGDATABASE')}"
    )
    try:
        engine = create_engine(url, pool_pre_ping=True, future=True)
        with engine.connect() as conn:
            daily_sql = text(
                """
                SELECT
                    w.tanggal::text AS tanggal,
                    w.tahun,
                    w.kuartal,
                    w.bulan,
                    w.nama_bulan,
                    w.periode,
                    k.kelompok_komoditas AS kelompok,
                    k.nama_komoditas AS komoditas,
                    wil.nama_provinsi AS provinsi,
                    wil.pulau,
                    f.harga::float AS harga,
                    f.flag_outlier,
                    f.perubahan_harian_pct::float AS perubahan_harian_pct,
                    f.upper_bound_rolling::float AS upper_bound_rolling,
                    f.lower_bound_rolling::float AS lower_bound_rolling,
                    f.is_outlier_rolling,
                    f.z_score::float AS z_score,
                    f.is_outlier_zscore
                FROM fact_harga_pangan f
                JOIN dim_waktu w ON f.waktu_id = w.waktu_id
                JOIN dim_wilayah wil ON f.wilayah_id = wil.wilayah_id
                JOIN dim_komoditas k ON f.komoditas_id = k.komoditas_id
                """
            )
            monthly_sql = text(
                """
                SELECT
                    k.kelompok_komoditas AS kelompok,
                    k.nama_komoditas AS komoditas,
                    wil.nama_provinsi AS provinsi,
                    wil.pulau,
                    m.periode,
                    m.harga_rata2::float AS harga_rata2,
                    m.harga_min::float AS harga_min,
                    m.harga_max::float AS harga_max,
                    m.jumlah_hari,
                    m.inflasi_mom_pct::float AS inflasi_mom_pct,
                    m.inflasi_yoy_pct::float AS inflasi_yoy_pct
                FROM fact_inflasi_bulanan m
                JOIN dim_wilayah wil ON m.wilayah_id = wil.wilayah_id
                JOIN dim_komoditas k ON m.komoditas_id = k.komoditas_id
                """
            )
            daily_df = pd.read_sql(daily_sql, conn)
            monthly_df = pd.read_sql(monthly_sql, conn)

            clusters_df: pd.DataFrame | None = None
            has_cluster_tbl = conn.execute(
                text(
                    "SELECT to_regclass('public.fact_cluster_kerentanan') IS NOT NULL"
                )
            ).scalar()
            if has_cluster_tbl:
                clusters_df = pd.read_sql(
                    text("SELECT * FROM fact_cluster_kerentanan"), conn
                )

        if daily_df.empty:
            LOGGER.warning("Tabel fact_harga_pangan kosong; fallback ke CSV lokal.")
            return None
        LOGGER.info(
            "Berhasil memuat data dari PostgreSQL 16 (harian=%s, bulanan=%s).",
            f"{len(daily_df):,}",
            f"{len(monthly_df):,}",
        )
        return daily_df, monthly_df, clusters_df
    except Exception as exc:
        LOGGER.warning("Koneksi PostgreSQL gagal (%s); fallback ke CSV lokal.", exc)
        return None


def _ensure_outlier_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Memastikan kolom outlier rolling tersedia jika fallback memakai CSV mentah."""
    if {
        "upper_bound_rolling",
        "lower_bound_rolling",
        "is_outlier_rolling",
        "z_score",
        "is_outlier_zscore",
    }.issubset(df.columns):
        return df

    LOGGER.info("Kolom outlier rolling belum ada; menghitung cepat dari data harian...")
    out = df.sort_values(["komoditas", "provinsi", "tanggal"]).reset_index(drop=True).copy()
    grp = out.groupby(["komoditas", "provinsi"])["harga"]
    q1 = grp.transform(lambda s: s.rolling(30, min_periods=10).quantile(0.25))
    q3 = grp.transform(lambda s: s.rolling(30, min_periods=10).quantile(0.75))
    iqr = (q3 - q1).where((q3 - q1) > 0, np.nan)
    out["upper_bound_rolling"] = (q3 + 1.5 * iqr).round(2)
    out["lower_bound_rolling"] = (q1 - 1.5 * iqr).clip(lower=0).round(2)
    out["is_outlier_rolling"] = np.where(
        iqr.notna() & ((out["harga"] > out["upper_bound_rolling"]) | (out["harga"] < out["lower_bound_rolling"])),
        "Ya",
        "Tidak",
    )
    mean = grp.transform(lambda s: s.rolling(30, min_periods=10).mean())
    std = grp.transform(lambda s: s.rolling(30, min_periods=10).std(ddof=1))
    out["z_score"] = ((out["harga"] - mean) / std.where(std > 0, np.nan)).round(4)
    out["is_outlier_zscore"] = np.where(
        out["z_score"].notna() & (out["z_score"].abs() > 3.0), "Ya", "Tidak"
    )
    return out


def _compute_kmeans_clusters(
    daily: pd.DataFrame, monthly: pd.DataFrame, k: int = 3
) -> pd.DataFrame:
    """K-Means sederhana (murni NumPy, deterministik) untuk kerentanan 34 provinsi."""
    d = daily.copy()
    d["_is_out"] = d["flag_outlier"].astype(str).str.strip().str.lower() == "ya"
    d["_is_roll"] = d["is_outlier_rolling"].astype(str).str.strip().str.lower() == "ya"

    feat = (
        d.groupby(["provinsi", "pulau"], as_index=False)
        .agg(
            harga_rata2=("harga", "mean"),
            volatilitas_harian=("perubahan_harian_pct", "std"),
            outlier_statis=("_is_out", "sum"),
            outlier_rolling=("_is_roll", "sum"),
        )
    )
    m_agg = (
        monthly.groupby("provinsi", as_index=False)
        .agg(
            inflasi_mom_rata2=("inflasi_mom_pct", "mean"),
            inflasi_yoy_rata2=("inflasi_yoy_pct", "mean"),
        )
    )
    feat = feat.merge(m_agg, on="provinsi", how="left").fillna(0.0)

    cols = ["harga_rata2", "volatilitas_harian", "inflasi_mom_rata2", "outlier_rolling"]
    x = feat[cols].to_numpy(dtype=float)
    std = x.std(axis=0)
    std[std == 0] = 1.0
    z = (x - x.mean(axis=0)) / std

    # Inisialisasi deterministik berbasis kuantil skor gabungan agar stabil
    composite = z.mean(axis=1)
    init_idx = [
        int(np.argmin(composite)),
        int(np.argsort(composite)[len(composite) // 2]),
        int(np.argmax(composite)),
    ]
    centroids = z[init_idx].copy()
    labels = np.zeros(len(z), dtype=int)
    for _ in range(50):
        dists = np.linalg.norm(z[:, None, :] - centroids[None, :, :], axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c in range(k):
            mask = labels == c
            if mask.any():
                centroids[c] = z[mask].mean(axis=0)

    cluster_risk = {c: float(centroids[c].mean()) for c in range(k)}
    ordered = sorted(cluster_risk, key=cluster_risk.get)
    label_map = {ordered[0]: "Aman", ordered[1]: "Sedang", ordered[2]: "Tinggi"}

    # Normalisasi skor 0..100 untuk kemudahan tampilan EWS
    c_min, c_max = float(composite.min()), float(composite.max())
    denom = (c_max - c_min) if (c_max - c_min) > 0 else 1.0
    feat["skor_kerentanan"] = np.round((composite - c_min) / denom * 100, 1)
    feat["cluster_id"] = labels
    feat["cluster_label"] = feat["cluster_id"].map(label_map)
    feat["harga_rata2"] = feat["harga_rata2"].round(0)
    feat["volatilitas_harian"] = feat["volatilitas_harian"].round(3)
    feat["inflasi_mom_rata2"] = feat["inflasi_mom_rata2"].round(2)
    feat["inflasi_yoy_rata2"] = feat["inflasi_yoy_rata2"].round(2)
    feat["outlier_statis"] = feat["outlier_statis"].astype(int)
    feat["outlier_rolling"] = feat["outlier_rolling"].astype(int)
    return feat.sort_values("skor_kerentanan", ascending=False).reset_index(drop=True)


@lru_cache(maxsize=1)
def get_dataset() -> dict[str, Any]:
    """Memuat dataset sekali ke memori (PostgreSQL 16 -> fallback CSV lokal)."""
    pg_result = _try_load_from_postgres()
    if pg_result is not None:
        daily, monthly, clusters = pg_result
        source = "postgres"
    else:
        daily_path = DEFAULT_ENRICHED_CSV if DEFAULT_ENRICHED_CSV.exists() else FALLBACK_DAILY_CSV
        if not daily_path.exists():
            raise RuntimeError(
                f"Dataset harian tidak ditemukan ('{DEFAULT_ENRICHED_CSV}' maupun '{FALLBACK_DAILY_CSV}')."
            )
        if not DEFAULT_MONTHLY_CSV.exists():
            raise RuntimeError(f"Dataset bulanan tidak ditemukan ('{DEFAULT_MONTHLY_CSV}').")
        LOGGER.info("Memuat dataset fallback lokal dari '%s' & '%s'", daily_path.name, DEFAULT_MONTHLY_CSV.name)
        daily = pd.read_csv(daily_path, encoding="utf-8-sig")
        daily = _ensure_outlier_columns(daily)
        monthly = pd.read_csv(DEFAULT_MONTHLY_CSV, encoding="utf-8-sig")
        clusters = None
        source = "local_csv"

    daily["tanggal"] = daily["tanggal"].astype(str)
    daily["periode"] = daily["periode"].astype(str)
    monthly["periode"] = monthly["periode"].astype(str)
    if clusters is None or clusters.empty:
        clusters = _compute_kmeans_clusters(daily, monthly)

    return {
        "source": source,
        "daily": daily,
        "monthly": monthly,
        "clusters": clusters,
        "last_date": str(daily["tanggal"].max()),
        "first_date": str(daily["tanggal"].min()),
    }


def _outlier_col(method: Literal["static", "rolling", "zscore"]) -> str:
    return {
        "static": "flag_outlier",
        "rolling": "is_outlier_rolling",
        "zscore": "is_outlier_zscore",
    }[method]


def _filter_daily(
    df: pd.DataFrame,
    start_date: str | None = None,
    end_date: str | None = None,
    kelompok: str | None = None,
    komoditas: str | None = None,
    provinsi: str | None = None,
    pulau: str | None = None,
) -> pd.DataFrame:
    out = df
    if start_date:
        out = out[out["tanggal"] >= start_date]
    if end_date:
        out = out[out["tanggal"] <= end_date]
    if kelompok and kelompok.lower() != "semua":
        out = out[out["kelompok"].str.lower() == kelompok.lower()]
    if komoditas and komoditas.lower() != "semua":
        out = out[out["komoditas"].str.lower() == komoditas.lower()]
    if provinsi and provinsi.lower() != "semua":
        out = out[out["provinsi"].str.lower() == provinsi.lower()]
    if pulau and pulau.lower() != "semua":
        out = out[out["pulau"].str.lower() == pulau.lower()]
    return out


def _filter_monthly(
    df: pd.DataFrame,
    start_date: str | None = None,
    end_date: str | None = None,
    kelompok: str | None = None,
    komoditas: str | None = None,
    provinsi: str | None = None,
    pulau: str | None = None,
) -> pd.DataFrame:
    out = df
    if start_date:
        out = out[out["periode"] >= start_date[:7]]
    if end_date:
        out = out[out["periode"] <= end_date[:7]]
    if kelompok and kelompok.lower() != "semua":
        out = out[out["kelompok"].str.lower() == kelompok.lower()]
    if komoditas and komoditas.lower() != "semua":
        out = out[out["komoditas"].str.lower() == komoditas.lower()]
    if provinsi and provinsi.lower() != "semua":
        out = out[out["provinsi"].str.lower() == provinsi.lower()]
    if pulau and pulau.lower() != "semua":
        out = out[out["pulau"].str.lower() == pulau.lower()]
    return out


def _clean_float(val: Any, digits: int = 2) -> float | None:
    if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
        return None
    return round(float(val), digits)


@app.get("/")
def root() -> dict[str, Any]:
    ds = get_dataset()
    return {
        "service": "BI PIHPS Analytics API",
        "status": "ok",
        "source": ds["source"],
        "last_date": ds["last_date"],
        "docs_url": "/docs",
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    ds = get_dataset()
    return {
        "status": "ok",
        "source": ds["source"],
        "rows_daily": int(len(ds["daily"])),
        "rows_monthly": int(len(ds["monthly"])),
        "first_date": ds["first_date"],
        "last_date": ds["last_date"],
    }


@app.get("/api/filters")
def get_filters() -> dict[str, Any]:
    ds = get_dataset()
    daily = ds["daily"]
    kom_map = (
        daily[["kelompok", "komoditas"]]
        .drop_duplicates()
        .sort_values(["kelompok", "komoditas"])
        .to_dict(orient="records")
    )
    prov_map = (
        daily[["pulau", "provinsi"]]
        .drop_duplicates()
        .sort_values(["pulau", "provinsi"])
        .to_dict(orient="records")
    )
    return {
        "source": ds["source"],
        "date_range": {"min": ds["first_date"], "max": ds["last_date"]},
        "kelompok": sorted(daily["kelompok"].unique().tolist()),
        "komoditas": sorted(daily["komoditas"].unique().tolist()),
        "komoditas_by_kelompok": kom_map,
        "pulau": sorted(daily["pulau"].unique().tolist()),
        "provinsi": sorted(daily["provinsi"].unique().tolist()),
        "provinsi_by_pulau": prov_map,
        "granularities": ["daily", "monthly", "quarterly"],
        "outlier_methods": ["static", "rolling", "zscore"],
        "event_markers": EVENT_MARKERS,
    }


@app.get("/api/kpi")
def get_kpi(
    start_date: str | None = Query(None, description="Format YYYY-MM-DD"),
    end_date: str | None = Query(None, description="Format YYYY-MM-DD"),
    kelompok: str | None = Query(None),
    komoditas: str | None = Query(None),
    provinsi: str | None = Query(None),
    pulau: str | None = Query(None),
    outlier_method: Literal["static", "rolling", "zscore"] = Query("rolling"),
) -> dict[str, Any]:
    ds = get_dataset()
    d = _filter_daily(ds["daily"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    m = _filter_monthly(ds["monthly"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    if d.empty:
        return {
            "source": ds["source"],
            "empty": True,
            "total_rows": 0,
            "avg_price": None,
            "max_daily_change_pct": None,
            "disparity_k02": None,
            "inflation_mom_pct": None,
            "inflation_yoy_pct": None,
            "outlier_count": 0,
            "outlier_method": outlier_method,
        }

    prov_means = d.groupby("provinsi")["harga"].mean()
    disparity_pct = (
        ((prov_means.max() - prov_means.min()) / prov_means.mean() * 100)
        if len(prov_means) >= 2 and prov_means.mean() > 0
        else 0.0
    )
    ocol = _outlier_col(outlier_method)
    outlier_count = int((d[ocol].astype(str).str.strip().str.lower() == "ya").sum())

    return {
        "source": ds["source"],
        "empty": False,
        "total_rows": int(len(d)),
        "avg_price": _clean_float(d["harga"].mean(), 0),
        "min_price": _clean_float(d["harga"].min(), 0),
        "max_price": _clean_float(d["harga"].max(), 0),
        "max_daily_change_pct": _clean_float(d["perubahan_harian_pct"].max(), 2),
        "disparity_k02": {
            "spread_rp": _clean_float(prov_means.max() - prov_means.min(), 0),
            "spread_pct": _clean_float(disparity_pct, 2),
            "highest_province": str(prov_means.idxmax()),
            "lowest_province": str(prov_means.idxmin()),
        },
        "inflation_mom_pct": _clean_float(m["inflasi_mom_pct"].mean(), 2) if not m.empty else None,
        "inflation_yoy_pct": _clean_float(m["inflasi_yoy_pct"].mean(), 2) if not m.empty else None,
        "outlier_method": outlier_method,
        "outlier_count": outlier_count,
    }


@app.get("/api/trend")
def get_trend(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    kelompok: str | None = Query(None),
    komoditas: str | None = Query(None),
    provinsi: str | None = Query(None),
    pulau: str | None = Query(None),
    granularity: Literal["daily", "monthly", "quarterly"] = Query("monthly"),
    outlier_method: Literal["static", "rolling", "zscore"] = Query("rolling"),
) -> dict[str, Any]:
    ds = get_dataset()
    d = _filter_daily(ds["daily"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    if d.empty:
        return {"source": ds["source"], "granularity": granularity, "points": [], "event_markers": []}

    ocol = _outlier_col(outlier_method)
    d = d.assign(_is_outlier=d[ocol].astype(str).str.strip().str.lower() == "ya")

    if granularity == "daily":
        key_col = "tanggal"
    elif granularity == "monthly":
        key_col = "periode"
    else:
        d = d.assign(_q=d["tahun"].astype(str) + "-" + d["kuartal"].astype(str))
        key_col = "_q"

    agg = (
        d.groupby(key_col, as_index=False)
        .agg(
            avg_price=("harga", "mean"),
            min_price=("harga", "min"),
            max_price=("harga", "max"),
            upper_bound_rolling=("upper_bound_rolling", "mean"),
            lower_bound_rolling=("lower_bound_rolling", "mean"),
            outlier_count=("_is_outlier", "sum"),
        )
        .sort_values(key_col)
    )

    points = [
        {
            "period": str(row[key_col]),
            "avg_price": _clean_float(row["avg_price"], 0),
            "min_price": _clean_float(row["min_price"], 0),
            "max_price": _clean_float(row["max_price"], 0),
            "upper_bound_rolling": _clean_float(row["upper_bound_rolling"], 0),
            "lower_bound_rolling": _clean_float(row["lower_bound_rolling"], 0),
            "outlier_count": int(row["outlier_count"]),
            "is_outlier": bool(row["outlier_count"] > 0),
        }
        for _, row in agg.iterrows()
    ]

    min_t, max_t = str(d["tanggal"].min()), str(d["tanggal"].max())
    markers = [e for e in EVENT_MARKERS if min_t <= e["tanggal"] <= max_t]

    return {
        "source": ds["source"],
        "granularity": granularity,
        "outlier_method": outlier_method,
        "points": points,
        "event_markers": markers,
    }


@app.get("/api/disparity")
def get_disparity(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    kelompok: str | None = Query(None),
    komoditas: str | None = Query(None),
    pulau: str | None = Query(None),
    outlier_method: Literal["static", "rolling", "zscore"] = Query("rolling"),
) -> dict[str, Any]:
    ds = get_dataset()
    d = _filter_daily(ds["daily"], start_date, end_date, kelompok, komoditas, None, pulau)
    m = _filter_monthly(ds["monthly"], start_date, end_date, kelompok, komoditas, None, pulau)
    if d.empty:
        return {"source": ds["source"], "national_avg": None, "provinces": []}

    nat_avg = float(d["harga"].mean())
    ocol = _outlier_col(outlier_method)
    d = d.assign(_is_out=d[ocol].astype(str).str.strip().str.lower() == "ya")

    p_agg = (
        d.groupby(["provinsi", "pulau"], as_index=False)
        .agg(
            avg_price=("harga", "mean"),
            min_price=("harga", "min"),
            max_price=("harga", "max"),
            outlier_count=("_is_out", "sum"),
        )
    )
    m_agg = (
        m.groupby("provinsi", as_index=False)
        .agg(
            inflasi_mom_pct=("inflasi_mom_pct", "mean"),
            inflasi_yoy_pct=("inflasi_yoy_pct", "mean"),
        )
    )
    cl_cols = ds["clusters"][["provinsi", "cluster_label", "skor_kerentanan"]]
    merged = p_agg.merge(m_agg, on="provinsi", how="left").merge(cl_cols, on="provinsi", how="left")
    merged["disparity_vs_national_pct"] = (merged["avg_price"] / nat_avg - 1.0) * 100
    merged = merged.sort_values("avg_price", ascending=False)

    provinces = [
        {
            "provinsi": row["provinsi"],
            "pulau": row["pulau"],
            "avg_price": _clean_float(row["avg_price"], 0),
            "min_price": _clean_float(row["min_price"], 0),
            "max_price": _clean_float(row["max_price"], 0),
            "disparity_vs_national_pct": _clean_float(row["disparity_vs_national_pct"], 2),
            "inflasi_mom_pct": _clean_float(row["inflasi_mom_pct"], 2),
            "inflasi_yoy_pct": _clean_float(row["inflasi_yoy_pct"], 2),
            "outlier_count": int(row["outlier_count"]),
            "cluster_label": row["cluster_label"] if pd.notna(row["cluster_label"]) else "Sedang",
            "skor_kerentanan": _clean_float(row["skor_kerentanan"], 1),
        }
        for _, row in merged.iterrows()
    ]
    return {
        "source": ds["source"],
        "national_avg": _clean_float(nat_avg, 0),
        "outlier_method": outlier_method,
        "provinces": provinces,
    }


@app.get("/api/clusters")
def get_clusters(
    label: Literal["Tinggi", "Sedang", "Aman"] | None = Query(None),
) -> dict[str, Any]:
    ds = get_dataset()
    cl = ds["clusters"].copy()
    counts = cl["cluster_label"].value_counts().to_dict()
    if label:
        cl = cl[cl["cluster_label"] == label]
    return {
        "source": ds["source"],
        "summary": {
            "Tinggi": int(counts.get("Tinggi", 0)),
            "Sedang": int(counts.get("Sedang", 0)),
            "Aman": int(counts.get("Aman", 0)),
        },
        "provinces": cl.to_dict(orient="records"),
    }


@app.get("/api/pivot")
def get_pivot(
    group_by: Literal["pulau", "provinsi", "kelompok", "komoditas"] = Query("pulau"),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    kelompok: str | None = Query(None),
    komoditas: str | None = Query(None),
    pulau: str | None = Query(None),
    provinsi: str | None = Query(None),
    outlier_method: Literal["static", "rolling", "zscore"] = Query("rolling"),
) -> dict[str, Any]:
    ds = get_dataset()
    d = _filter_daily(ds["daily"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    m = _filter_monthly(ds["monthly"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    if d.empty:
        return {"source": ds["source"], "group_by": group_by, "rows": []}

    ocol = _outlier_col(outlier_method)
    d = d.assign(_is_out=d[ocol].astype(str).str.strip().str.lower() == "ya")
    p_agg = (
        d.groupby(group_by, as_index=False)
        .agg(
            avg_price=("harga", "mean"),
            min_price=("harga", "min"),
            max_price=("harga", "max"),
            total_obs=("harga", "size"),
            outlier_count=("_is_out", "sum"),
        )
    )
    m_agg = (
        m.groupby(group_by, as_index=False)
        .agg(
            inflasi_mom_pct=("inflasi_mom_pct", "mean"),
            inflasi_yoy_pct=("inflasi_yoy_pct", "mean"),
        )
    )
    merged = p_agg.merge(m_agg, on=group_by, how="left").sort_values("avg_price", ascending=False)
    rows = [
        {
            "key": str(row[group_by]),
            "avg_price": _clean_float(row["avg_price"], 0),
            "min_price": _clean_float(row["min_price"], 0),
            "max_price": _clean_float(row["max_price"], 0),
            "inflasi_mom_pct": _clean_float(row["inflasi_mom_pct"], 2),
            "inflasi_yoy_pct": _clean_float(row["inflasi_yoy_pct"], 2),
            "total_obs": int(row["total_obs"]),
            "outlier_count": int(row["outlier_count"]),
        }
        for _, row in merged.iterrows()
    ]
    return {"source": ds["source"], "group_by": group_by, "rows": rows}


@app.get("/api/export")
def export_data(
    format: Literal["csv", "xlsx"] = Query("xlsx"),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    kelompok: str | None = Query(None),
    komoditas: str | None = Query(None),
    provinsi: str | None = Query(None),
    pulau: str | None = Query(None),
    max_rows: int = Query(50000, ge=1, le=300000),
) -> StreamingResponse:
    ds = get_dataset()
    filtered = _filter_daily(ds["daily"], start_date, end_date, kelompok, komoditas, provinsi, pulau)
    if filtered.empty:
        raise HTTPException(status_code=404, detail="Tidak ada data yang cocok dengan filter aktif.")
    export_df = filtered.head(max_rows).copy()

    if format == "csv":
        buf = io.StringIO()
        export_df.to_csv(buf, index=False, encoding="utf-8-sig")
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="pihps_export.csv"'},
        )

    xlsx_buf = io.BytesIO()
    with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
        export_df.to_excel(writer, sheet_name="data_terfilter", index=False)
        ringkas = (
            export_df.groupby(["kelompok", "komoditas"], as_index=False)
            .agg(harga_rata2=("harga", "mean"), harga_min=("harga", "min"), harga_max=("harga", "max"))
        )
        ringkas["harga_rata2"] = ringkas["harga_rata2"].round(0)
        ringkas.to_excel(writer, sheet_name="ringkasan", index=False)
    xlsx_buf.seek(0)
    return StreamingResponse(
        xlsx_buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="pihps_export.xlsx"'},
    )
