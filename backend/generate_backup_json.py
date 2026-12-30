"""Generate static JSON and JavaScript snapshots for offline dashboard demos."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from fastapi.testclient import TestClient

os.environ["USE_POSTGRES"] = "false"

from backend.app import (
    DEFAULT_ENRICHED_CSV,
    DEFAULT_MONTHLY_CSV,
    FALLBACK_DAILY_CSV,
    app,
)

LOGGER = logging.getLogger("bi_pihps.backup")
ROOT_DIR = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT_DIR / "dashboard"


def _get_snapshot(client: TestClient) -> dict[str, object]:
    requests = {
        "health": ("/api/health", {}),
        "filters": ("/api/filters", {}),
        "kpi_all": ("/api/kpi", {}),
        "trend_monthly": ("/api/trend", {"granularity": "monthly"}),
        "trend_quarterly": ("/api/trend", {"granularity": "quarterly"}),
        "disparity_all": ("/api/disparity", {}),
        "clusters": ("/api/clusters", {}),
        "pivot_pulau": ("/api/pivot", {"group_by": "pulau"}),
        "pivot_kelompok": ("/api/pivot", {"group_by": "kelompok"}),
        "pivot_komoditas": ("/api/pivot", {"group_by": "komoditas"}),
    }
    snapshot: dict[str, object] = {}
    for key, (path, params) in requests.items():
        response = client.get(path, params=params)
        response.raise_for_status()
        snapshot[key] = response.json()
        LOGGER.info("Snapshot %-18s: HTTP %s", key, response.status_code)
    return snapshot


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    daily_path = DEFAULT_ENRICHED_CSV if DEFAULT_ENRICHED_CSV.exists() else FALLBACK_DAILY_CSV
    missing_paths = [path for path in (daily_path, DEFAULT_MONTHLY_CSV) if not path.exists()]
    if missing_paths:
        missing = ", ".join(str(path) for path in missing_paths)
        LOGGER.error("Dataset fallback belum lengkap; file yang diperlukan tidak ditemukan: %s", missing)
        raise SystemExit(1)

    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)

    with TestClient(app) as client:
        snapshot = _get_snapshot(client)

    json_path = DASHBOARD_DIR / "pihps_backup_data.json"
    js_path = DASHBOARD_DIR / "pihps_backup_data.js"
    json_content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    json_path.write_text(json_content, encoding="utf-8")
    js_path.write_text(
        f"window.PIHPS_BACKUP_DATA = {json_content};",
        encoding="utf-8",
    )

    for path in (json_path, js_path):
        LOGGER.info("Berhasil membuat %s (%s byte)", path, path.stat().st_size)


if __name__ == "__main__":
    main()
