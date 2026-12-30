from __future__ import annotations

import io
import os
import zipfile

import pandas as pd
import pytest
from fastapi.testclient import TestClient

os.environ["USE_POSTGRES"] = "false"

from backend import app as api


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    provinces = [f"Provinsi {number:02d}" for number in range(1, 35)]
    islands = ["Sumatera", "Jawa", "Kalimantan", "Sulawesi", "Bali Nusa Tenggara", "Maluku Papua"]
    daily = pd.DataFrame(
        [
            {
                "tanggal": "2026-01-01",
                "tahun": 2026,
                "kuartal": "Q1",
                "bulan": 1,
                "nama_bulan": "Januari",
                "periode": "2026-01",
                "kelompok": "Pangan pokok",
                "komoditas": "Beras",
                "provinsi": province,
                "pulau": islands[index % len(islands)],
                "harga": 15000 + index * 100,
                "flag_outlier": "Tidak",
                "perubahan_harian_pct": 0.5,
                "upper_bound_rolling": 16000,
                "lower_bound_rolling": 14000,
                "is_outlier_rolling": "Tidak",
                "z_score": 0.0,
                "is_outlier_zscore": "Tidak",
            }
            for index, province in enumerate(provinces)
        ]
    )
    monthly = pd.DataFrame(
        [
            {
                "kelompok": "Pangan pokok",
                "komoditas": "Beras",
                "provinsi": province,
                "pulau": islands[index % len(islands)],
                "periode": "2026-01",
                "harga_rata2": 15000 + index * 100,
                "harga_min": 14500 + index * 100,
                "harga_max": 15500 + index * 100,
                "jumlah_hari": 1,
                "inflasi_mom_pct": 0.2,
                "inflasi_yoy_pct": 1.0,
            }
            for index, province in enumerate(provinces)
        ]
    )
    clusters = pd.DataFrame(
        [
            {
                "provinsi": province,
                "pulau": islands[index % len(islands)],
                "cluster_label": ("Tinggi", "Sedang", "Aman")[index % 3],
                "skor_kerentanan": float(100 - index),
            }
            for index, province in enumerate(provinces)
        ]
    )
    dataset = {
        "source": "local_csv",
        "daily": daily,
        "monthly": monthly,
        "clusters": clusters,
        "first_date": "2026-01-01",
        "last_date": "2026-01-01",
    }
    monkeypatch.setattr(api, "get_dataset", lambda: dataset)
    monkeypatch.setenv("USE_POSTGRES", "false")

    with TestClient(api.app) as test_client:
        yield test_client


def test_main_api_endpoints_return_ok(client: TestClient) -> None:
    requests = (
        ("/api/health", {}),
        ("/api/filters", {}),
        ("/api/kpi", {}),
        ("/api/trend", {}),
        ("/api/disparity", {}),
        ("/api/clusters", {}),
        ("/api/pivot", {}),
        ("/api/export", {"format": "csv"}),
        ("/api/export", {"format": "xlsx"}),
    )

    for path, params in requests:
        response = client.get(path, params=params)
        assert response.status_code == 200, f"{path} returned {response.status_code}"


def test_clusters_and_disparity_cover_all_provinces(client: TestClient) -> None:
    clusters = client.get("/api/clusters")
    assert clusters.status_code == 200
    cluster_provinces = clusters.json()["provinces"]
    assert len(cluster_provinces) == 34
    assert len({row["provinsi"] for row in cluster_provinces}) == 34
    assert {row["cluster_label"] for row in cluster_provinces} <= {"Tinggi", "Sedang", "Aman"}

    disparity = client.get("/api/disparity")
    assert disparity.status_code == 200
    provinces = disparity.json()["provinces"]
    assert len(provinces) == 34
    assert len({row["provinsi"] for row in provinces}) == 34
    assert all(row["provinsi"] is not None and row["pulau"] is not None for row in provinces)


def test_xlsx_export_is_a_nonempty_excel_workbook(client: TestClient) -> None:
    response = client.get("/api/export", params={"format": "xlsx"})

    assert response.status_code == 200
    assert response.content
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    with zipfile.ZipFile(io.BytesIO(response.content)) as workbook:
        assert "xl/workbook.xml" in workbook.namelist()


def test_empty_filter_does_not_raise_server_error(client: TestClient) -> None:
    response = client.get("/api/kpi", params={"komoditas": "TidakAda"})

    assert response.status_code == 200
    assert response.json()["empty"] is True
    assert response.json()["total_rows"] == 0
