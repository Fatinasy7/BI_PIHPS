from __future__ import annotations

import pandas as pd

from etl.enrich_and_audit import deduplicate_by_key


def test_deduplicate_by_key_keeps_first_row_and_does_not_impute_nulls() -> None:
    source = pd.DataFrame(
        [
            {
                "tanggal": "2026-01-01",
                "provinsi": "Aceh",
                "komoditas": "Beras",
                "harga": 15000,
                "perubahan_harian_pct": None,
            },
            {
                "tanggal": "2026-01-01",
                "provinsi": "Aceh",
                "komoditas": "Beras",
                "harga": 15100,
                "perubahan_harian_pct": None,
            },
            {
                "tanggal": "2026-01-02",
                "provinsi": "Aceh",
                "komoditas": "Beras",
                "harga": 15050,
                "perubahan_harian_pct": 0.33,
            },
        ]
    )

    cleaned, removed = deduplicate_by_key(
        source, ["tanggal", "provinsi", "komoditas"], "harian"
    )

    assert removed == 1
    assert len(cleaned) == 2
    assert cleaned.iloc[0]["harga"] == 15000
    assert pd.isna(cleaned.iloc[0]["perubahan_harian_pct"])
    assert len(source) == 3
