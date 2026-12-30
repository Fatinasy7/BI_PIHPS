"""Pengayaan deteksi outlier dinamis & audit kualitas data PIHPS.

Skrip ini TIDAK mengubah file sumber asli. Semua hasil disimpan di folder
output (default: ``etl/output/``).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

LOGGER = logging.getLogger("pihps_etl.enrich_and_audit")

EXPECTED_DAILY_COLUMNS = [
    "tanggal",
    "tahun",
    "kuartal",
    "bulan",
    "nama_bulan",
    "periode",
    "kelompok",
    "komoditas",
    "provinsi",
    "pulau",
    "harga",
    "flag_outlier",
    "perubahan_harian_pct",
]

EXPECTED_MONTHLY_COLUMNS = [
    "kelompok",
    "komoditas",
    "provinsi",
    "pulau",
    "periode",
    "harga_rata2",
    "harga_min",
    "harga_max",
    "jumlah_hari",
    "inflasi_mom_pct",
    "inflasi_yoy_pct",
]

ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


def configure_logging(verbose: bool = False) -> None:
    """Mengatur format logging agar rapi dan mudah dibaca di terminal."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def validate_columns(df: pd.DataFrame, expected: list[str], label: str) -> dict[str, Any]:
    """Memeriksa kelengkapan kolom terhadap skema yang diharapkan."""
    actual = list(df.columns)
    missing = [col for col in expected if col not in actual]
    extra = [col for col in actual if col not in expected]
    if missing:
        raise ValueError(f"Kolom wajib hilang pada dataset {label}: {missing}")
    return {
        "actual_columns": actual,
        "missing_columns": missing,
        "extra_columns": extra,
    }


def load_csv_safe(path: Path, label: str) -> pd.DataFrame:
    """Membaca CSV dengan pesan error yang ramah pengguna."""
    if not path.exists():
        raise FileNotFoundError(
            f"File sumber {label} tidak ditemukan di '{path}'. "
            "Pastikan path sudah benar atau gunakan argumen --daily / --monthly."
        )
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
    except Exception as exc:  # pragma: no cover - defensive runtime check
        raise RuntimeError(f"Gagal membaca CSV {label} ('{path}'): {exc}") from exc
    LOGGER.info("Berhasil memuat %s: %s baris, %s kolom", label, f"{len(df):,}", df.shape[1])
    return df


def deduplicate_by_key(
    df: pd.DataFrame, keys: list[str], label: str
) -> tuple[pd.DataFrame, int]:
    """Menghapus baris duplikat berdasarkan composite key, mempertahankan baris pertama."""
    missing = [key for key in keys if key not in df.columns]
    if missing:
        raise ValueError(f"Kolom kunci {missing} tidak ditemukan pada dataset {label}.")

    duplicate_rows = int(df.duplicated(subset=keys).sum())
    if duplicate_rows:
        LOGGER.warning(
            "Dataset %s memiliki %d duplikat berdasarkan %s; baris pertama dipertahankan.",
            label,
            duplicate_rows,
            keys,
        )
    return df.drop_duplicates(subset=keys, keep="first").copy(), duplicate_rows


def analyze_daily_change_nulls(df_sorted: pd.DataFrame) -> dict[str, int]:
    """Mengkategorikan penyebab nilai null pada kolom ``perubahan_harian_pct``."""
    group_keys = ["komoditas", "provinsi"]
    na_mask = df_sorted["perubahan_harian_pct"].isna()

    is_first = df_sorted.groupby(group_keys).cumcount() == 0
    is_outlier = df_sorted["flag_outlier"].astype(str).str.strip().str.lower() == "ya"
    prev_is_outlier = (
        df_sorted.groupby(group_keys)["flag_outlier"]
        .shift(1)
        .astype(str)
        .str.strip()
        .str.lower()
        == "ya"
    )
    prev_date = df_sorted.groupby(group_keys)["tanggal_dt"].shift(1)
    # Menggunakan business day delta untuk mendeteksi jeda > 1 hari kerja
    day_gap_bd = np.busday_count(
        prev_date.fillna(df_sorted["tanggal_dt"]).to_numpy(dtype="datetime64[D]"),
        df_sorted["tanggal_dt"].to_numpy(dtype="datetime64[D]"),
    )
    has_gap = (~is_first) & (day_gap_bd > 1)

    cat_first = na_mask & is_first
    cat_outlier = na_mask & (~cat_first) & is_outlier
    cat_after_outlier = na_mask & (~cat_first) & (~cat_outlier) & prev_is_outlier
    cat_date_gap = na_mask & (~cat_first) & (~cat_outlier) & (~cat_after_outlier) & has_gap
    cat_other = (
        na_mask
        & (~cat_first)
        & (~cat_outlier)
        & (~cat_after_outlier)
        & (~cat_date_gap)
    )

    return {
        "total_null": int(na_mask.sum()),
        "hari_pertama_seri": int(cat_first.sum()),
        "baris_flag_outlier_ya": int(cat_outlier.sum()),
        "baris_tepat_setelah_outlier": int(cat_after_outlier.sum()),
        "jeda_lebih_dari_1_hari_kerja": int(cat_date_gap.sum()),
        "lainnya": int(cat_other.sum()),
    }


def compute_rolling_outliers(
    df: pd.DataFrame,
    window: int = 30,
    min_periods: int = 10,
    z_threshold: float = 3.0,
) -> pd.DataFrame:
    """Menghitung Rolling IQR dan Rolling Z-Score per (komoditas, provinsi)."""
    LOGGER.info(
        "Menghitung Rolling IQR & Z-Score (window=%d, min_periods=%d, |z|>%.1f)...",
        window,
        min_periods,
        z_threshold,
    )
    enriched = df.sort_values(["komoditas", "provinsi", "tanggal"]).reset_index(drop=True).copy()
    grouped_price = enriched.groupby(["komoditas", "provinsi"])["harga"]

    q1 = grouped_price.transform(
        lambda s: s.rolling(window=window, min_periods=min_periods).quantile(0.25)
    )
    q3 = grouped_price.transform(
        lambda s: s.rolling(window=window, min_periods=min_periods).quantile(0.75)
    )
    iqr = q3 - q1

    # Hindari batas terlalu sempit / anomali palsu saat IQR == 0
    valid_iqr = iqr.where(iqr > 0, np.nan)
    upper_iqr = (q3 + 1.5 * valid_iqr).round(2)
    lower_iqr = (q1 - 1.5 * valid_iqr).clip(lower=0).round(2)

    is_outlier_iqr = (
        valid_iqr.notna()
        & ((enriched["harga"] > upper_iqr) | (enriched["harga"] < lower_iqr))
    )

    roll_mean = grouped_price.transform(
        lambda s: s.rolling(window=window, min_periods=min_periods).mean()
    )
    roll_std = grouped_price.transform(
        lambda s: s.rolling(window=window, min_periods=min_periods).std(ddof=1)
    )
    safe_std = roll_std.where(roll_std > 0, np.nan)
    z_score = ((enriched["harga"] - roll_mean) / safe_std).round(4)
    is_outlier_z = z_score.notna() & (z_score.abs() > z_threshold)

    enriched["upper_bound_rolling"] = upper_iqr
    enriched["lower_bound_rolling"] = lower_iqr
    enriched["is_outlier_rolling"] = np.where(is_outlier_iqr, "Ya", "Tidak")
    enriched["z_score"] = z_score
    enriched["is_outlier_zscore"] = np.where(is_outlier_z, "Ya", "Tidak")
    return enriched


def build_audit_report(
    daily_raw: pd.DataFrame,
    daily_enriched: pd.DataFrame,
    monthly: pd.DataFrame,
    window: int,
    min_periods: int,
    z_threshold: float,
    monthly_cleaned: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Menyusun laporan audit kualitas data dan perbandingan outlier."""
    daily_col_check = validate_columns(daily_raw, EXPECTED_DAILY_COLUMNS, "harian")
    monthly_col_check = validate_columns(monthly, EXPECTED_MONTHLY_COLUMNS, "bulanan")

    tanggal_str = daily_raw["tanggal"].astype(str).str.strip()
    iso_invalid = int((~tanggal_str.str.match(ISO_DATE_PATTERN)).sum())

    daily_sorted = daily_enriched.copy()
    daily_sorted["tanggal_dt"] = pd.to_datetime(daily_sorted["tanggal"], errors="coerce")
    invalid_parsed_dates = int(daily_sorted["tanggal_dt"].isna().sum())

    dup_daily = int(
        daily_raw.duplicated(subset=["komoditas", "provinsi", "tanggal"]).sum()
    )
    dup_monthly = int(
        monthly.duplicated(subset=["komoditas", "provinsi", "periode"]).sum()
    )
    monthly_output_rows = (
        len(monthly_cleaned) if monthly_cleaned is not None else len(monthly) - dup_monthly
    )

    harga_non_positive = int((daily_raw["harga"] <= 0).sum())
    harga_null = int(daily_raw["harga"].isna().sum())
    daily_nulls = {col: int(cnt) for col, cnt in daily_raw.isna().sum().items()}
    monthly_nulls = {col: int(cnt) for col, cnt in monthly.isna().sum().items()}

    pct_null_breakdown = analyze_daily_change_nulls(daily_sorted)

    static_ya = int(
        (daily_enriched["flag_outlier"].astype(str).str.strip().str.lower() == "ya").sum()
    )
    rolling_ya = int((daily_enriched["is_outlier_rolling"] == "Ya").sum())
    zscore_ya = int((daily_enriched["is_outlier_zscore"] == "Ya").sum())
    overlap_static_rolling = int(
        (
            (daily_enriched["flag_outlier"].astype(str).str.strip().str.lower() == "ya")
            & (daily_enriched["is_outlier_rolling"] == "Ya")
        ).sum()
    )
    overlap_rolling_zscore = int(
        (
            (daily_enriched["is_outlier_rolling"] == "Ya")
            & (daily_enriched["is_outlier_zscore"] == "Ya")
        ).sum()
    )

    per_komoditas_df = (
        daily_enriched.assign(
            _static=daily_enriched["flag_outlier"].astype(str).str.strip().str.lower() == "ya",
            _rolling=daily_enriched["is_outlier_rolling"] == "Ya",
            _zscore=daily_enriched["is_outlier_zscore"] == "Ya",
        )
        .groupby(["kelompok", "komoditas"], as_index=False)
        .agg(
            baris=("harga", "size"),
            outlier_statis=("_static", "sum"),
            outlier_rolling=("_rolling", "sum"),
            outlier_zscore=("_zscore", "sum"),
        )
        .sort_values(["kelompok", "komoditas"])
    )
    per_komoditas = [
        {
            "kelompok": row["kelompok"],
            "komoditas": row["komoditas"],
            "baris": int(row["baris"]),
            "outlier_statis": int(row["outlier_statis"]),
            "outlier_rolling": int(row["outlier_rolling"]),
            "outlier_zscore": int(row["outlier_zscore"]),
        }
        for _, row in per_komoditas_df.iterrows()
    ]

    return {
        "parameter_rolling": {
            "window_hari_kerja": window,
            "min_periods": min_periods,
            "z_score_threshold": z_threshold,
        },
        "dataset_harian": {
            "jumlah_baris": int(len(daily_raw)),
            "jumlah_baris_masuk": int(len(daily_raw)),
            "jumlah_baris_keluar": int(len(daily_enriched)),
            "jumlah_duplikat_dihapus": dup_daily,
            "jumlah_nilai_diimputasi": 0,
            "kebijakan_missing_values": (
                "Tidak dilakukan imputasi; nilai null dipertahankan dan dilaporkan."
            ),
            "jumlah_kolom_awal": int(daily_raw.shape[1]),
            "jumlah_kolom_enriched": int(daily_enriched.shape[1]),
            "validasi_kolom": daily_col_check,
            "tipe_data": {col: str(dtype) for col, dtype in daily_raw.dtypes.items()},
            "rentang_tanggal": {
                "awal": str(daily_raw["tanggal"].min()),
                "akhir": str(daily_raw["tanggal"].max()),
                "jumlah_hari_kerja": int(daily_raw["tanggal"].nunique()),
            },
            "cakupan": {
                "jumlah_komoditas": int(daily_raw["komoditas"].nunique()),
                "jumlah_kelompok": int(daily_raw["kelompok"].nunique()),
                "jumlah_provinsi": int(daily_raw["provinsi"].nunique()),
                "jumlah_pulau": int(daily_raw["pulau"].nunique()),
            },
            "tanggal_bukan_iso": iso_invalid,
            "tanggal_gagal_parse": invalid_parsed_dates,
            "duplikat_composite_key": dup_daily,
            "harga_null": harga_null,
            "harga_kurang_sama_dengan_nol": harga_non_positive,
            "harga_min": float(daily_raw["harga"].min()),
            "harga_max": float(daily_raw["harga"].max()),
            "null_per_kolom": daily_nulls,
            "rincian_null_perubahan_harian_pct": pct_null_breakdown,
        },
        "dataset_bulanan": {
            "jumlah_baris": int(len(monthly)),
            "jumlah_baris_masuk": int(len(monthly)),
            "jumlah_baris_keluar": int(monthly_output_rows),
            "jumlah_duplikat_dihapus": dup_monthly,
            "jumlah_nilai_diimputasi": 0,
            "kebijakan_missing_values": (
                "Tidak dilakukan imputasi; nilai null MoM/YoY dipertahankan dan dilaporkan."
            ),
            "jumlah_kolom": int(monthly.shape[1]),
            "validasi_kolom": monthly_col_check,
            "tipe_data": {col: str(dtype) for col, dtype in monthly.dtypes.items()},
            "rentang_periode": {
                "awal": str(monthly["periode"].min()),
                "akhir": str(monthly["periode"].max()),
                "jumlah_periode": int(monthly["periode"].nunique()),
            },
            "duplikat_composite_key": dup_monthly,
            "null_per_kolom": monthly_nulls,
        },
        "perbandingan_outlier": {
            "statis_flag_outlier_ya": static_ya,
            "rolling_iqr_ya": rolling_ya,
            "rolling_zscore_ya": zscore_ya,
            "irisan_statis_dan_rolling": overlap_static_rolling,
            "irisan_rolling_dan_zscore": overlap_rolling_zscore,
            "persentase_rolling_iqr": round(rolling_ya / len(daily_enriched) * 100, 3),
            "persentase_rolling_zscore": round(zscore_ya / len(daily_enriched) * 100, 3),
            "per_komoditas": per_komoditas,
        },
    }


def log_summary(report: dict[str, Any]) -> None:
    """Mencetak ringkasan mudah dibaca ke terminal melalui logger."""
    dh = report["dataset_harian"]
    db = report["dataset_bulanan"]
    po = report["perbandingan_outlier"]
    pct_null = dh["rincian_null_perubahan_harian_pct"]

    LOGGER.info("=== RINGKASAN AUDIT KUALITAS DATA PIHPS ===")
    LOGGER.info(
        "Harian  : masuk=%s | keluar=%s | duplikat_dihapus=%d | harga_null=%d | "
        "harga<=0=%d | tanggal_bukan_iso=%d | %s s/d %s (%d hari kerja)",
        f"{dh['jumlah_baris']:,}",
        f"{dh['jumlah_baris_keluar']:,}",
        dh["jumlah_duplikat_dihapus"],
        dh["harga_null"],
        dh["harga_kurang_sama_dengan_nol"],
        dh["tanggal_bukan_iso"],
        dh["rentang_tanggal"]["awal"],
        dh["rentang_tanggal"]["akhir"],
        dh["rentang_tanggal"]["jumlah_hari_kerja"],
    )
    LOGGER.info(
        "Bulanan : masuk=%s | keluar=%s | duplikat_dihapus=%d | %s s/d %s (%d periode)",
        f"{db['jumlah_baris']:,}",
        f"{db['jumlah_baris_keluar']:,}",
        db["jumlah_duplikat_dihapus"],
        db["rentang_periode"]["awal"],
        db["rentang_periode"]["akhir"],
        db["rentang_periode"]["jumlah_periode"],
    )
    LOGGER.info(
        "Null perubahan_harian_pct (total=%d): hari_pertama=%d, flag_outlier=%d, "
        "setelah_outlier=%d, jeda>1_hari_kerja=%d, lainnya=%d",
        pct_null["total_null"],
        pct_null["hari_pertama_seri"],
        pct_null["baris_flag_outlier_ya"],
        pct_null["baris_tepat_setelah_outlier"],
        pct_null["jeda_lebih_dari_1_hari_kerja"],
        pct_null["lainnya"],
    )
    LOGGER.info(
        "Outlier : statis=%d | rolling_IQR=%d (%.3f%%) | rolling_ZScore=%d (%.3f%%) | "
        "irisan(statis∩rolling)=%d | irisan(rolling∩zscore)=%d",
        po["statis_flag_outlier_ya"],
        po["rolling_iqr_ya"],
        po["persentase_rolling_iqr"],
        po["rolling_zscore_ya"],
        po["persentase_rolling_zscore"],
        po["irisan_statis_dan_rolling"],
        po["irisan_rolling_dan_zscore"],
    )


def parse_args() -> argparse.Namespace:
    """Mendefinisikan argumen CLI."""
    parser = argparse.ArgumentParser(
        description="Audit kualitas data & hitung Rolling IQR/Z-Score pada dataset PIHPS."
    )
    parser.add_argument(
        "--daily",
        type=Path,
        default=Path("pihps_harian_rapi.csv"),
        help="Path ke file pihps_harian_rapi.csv",
    )
    parser.add_argument(
        "--monthly",
        type=Path,
        default=Path("pihps_inflasi_bulanan_rapi.csv"),
        help="Path ke file pihps_inflasi_bulanan_rapi.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("etl/output"),
        help="Folder output hasil enrichment dan laporan JSON",
    )
    parser.add_argument("--window", type=int, default=30, help="Window hari kerja rolling (default: 30)")
    parser.add_argument("--min-periods", type=int, default=10, help="Minimum observasi rolling (default: 10)")
    parser.add_argument("--z-threshold", type=float, default=3.0, help="Ambang |z-score| (default: 3.0)")
    parser.add_argument("--verbose", action="store_true", help="Tampilkan log debug")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_logging(args.verbose)
    try:
        daily_raw = load_csv_safe(args.daily, "harian")
        monthly_raw = load_csv_safe(args.monthly, "bulanan")

        validate_columns(daily_raw, EXPECTED_DAILY_COLUMNS, "harian")
        validate_columns(monthly_raw, EXPECTED_MONTHLY_COLUMNS, "bulanan")

        daily_cleaned, _ = deduplicate_by_key(
            daily_raw, ["tanggal", "provinsi", "komoditas"], "harian"
        )
        monthly_cleaned, _ = deduplicate_by_key(
            monthly_raw, ["periode", "provinsi", "komoditas"], "bulanan"
        )

        daily_enriched = compute_rolling_outliers(
            daily_cleaned,
            window=args.window,
            min_periods=args.min_periods,
            z_threshold=args.z_threshold,
        )
        report = build_audit_report(
            daily_raw,
            daily_enriched,
            monthly_raw,
            window=args.window,
            min_periods=args.min_periods,
            z_threshold=args.z_threshold,
            monthly_cleaned=monthly_cleaned,
        )

        args.output_dir.mkdir(parents=True, exist_ok=True)
        out_csv = args.output_dir / "pihps_harian_enriched.csv"
        out_monthly = args.output_dir / "pihps_inflasi_bulanan_clean.csv"
        out_json = args.output_dir / "laporan_kualitas_data.json"

        daily_enriched.to_csv(out_csv, index=False, encoding="utf-8-sig")
        monthly_cleaned.to_csv(out_monthly, index=False, encoding="utf-8-sig")
        out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        log_summary(report)
        LOGGER.info("File enriched disimpan ke: %s", out_csv)
        LOGGER.info("File bulanan bersih disimpan ke: %s", out_monthly)
        LOGGER.info("Laporan audit disimpan ke: %s", out_json)
        return 0
    except Exception as exc:
        LOGGER.error("Proses enrich_and_audit gagal: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
