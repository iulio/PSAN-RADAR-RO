"""Tests for analytics endpoints: history and compare."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from datetime import datetime, timezone

import httpx
import pytest
from fastapi import FastAPI

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import routers.analytics as analytics_module
from services.geospatial import get_uat_entry_or_404


def _sample_uat(siruta: int, name: str, county: str, rvi: float | None = None, status: str = "ESTIMATED") -> dict:
    # Different base values for different UATs to test delta calculations
    if siruta == 240009:  # Baseline
        san, energy, edu, marg = 0.7, 0.8, 0.5, 0.6
    elif siruta == 240010:
        san, energy, edu, marg = 0.6, 0.7, 0.4, 0.5
    elif siruta == 240011:
        san, energy, edu, marg = 0.5, 0.6, 0.3, 0.4
    else:
        san, energy, edu, marg = 0.6, 0.7, 0.4, 0.5
    
    return {
        "props": {
            "siruta": siruta,
            "uat_name": name,
            "county": county,
            "rvi_score": rvi,
            "i_sanitation": san if rvi is not None else None,
            "i_energy": energy if rvi is not None else None,
            "i_education": edu if rvi is not None else None,
            "i_marginalization": marg if rvi is not None else None,
            "assessment_status": status,
            "last_field_survey": "2024-01-15T10:00:00+00:00",
            "data_reference_date": "2024-01-15T10:00:00+00:00",
        }
    }


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch):
    app = FastAPI()
    app.include_router(analytics_module.router)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as value:
        yield value


@pytest.fixture
def mock_uat_data(monkeypatch: pytest.MonkeyPatch):
    """Mock UAT data for testing."""
    uat_data = {
        240009: _sample_uat(240009, "Ceatalchioi", "Tulcea", 62.5, "ESTIMATED"),
        240010: _sample_uat(240010, "Isaccea", "Tulcea", 55.0, "ESTIMATED"),
        240011: _sample_uat(240011, "Somova", "Tulcea", 48.0, "GROUND_VERIFIED"),
        240012: _sample_uat(240012, "Mihail Kogalniceanu", "Tulcea", None, "UNAVAILABLE"),
    }

    def mock_get_uat_entry_or_404(siruta: int):
        if siruta not in uat_data:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"UAT {siruta} not found")
        return uat_data[siruta]

    monkeypatch.setattr(analytics_module, "get_uat_entry_or_404", mock_get_uat_entry_or_404)
    monkeypatch.setattr("services.geospatial.get_uat_entry_or_404", mock_get_uat_entry_or_404)
    return uat_data


@pytest.fixture
def mock_history(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Mock history file for testing."""
    history_file = tmp_path / "assessment_history.jsonl"
    
    # Write some history records - note: earlier date first for sorting test
    records = [
        {
            "siruta": 240009,
            "uat_name": "Ceatalchioi",
            "county": "Tulcea",
            "observed_at": "2022-06-20T10:00:00+00:00",
            "source": "SATELLITE_ESTIMATE",
            "assessment_status": "ESTIMATED",
            "rvi_score": 60.5,
            "i_sanitation": 0.58,
            "i_energy": 0.68,
            "i_education": 0.40,
            "i_marginalization": 0.50,
        },
        {
            "siruta": 240009,
            "uat_name": "Ceatalchioi",
            "county": "Tulcea",
            "observed_at": "2023-01-15T10:00:00+00:00",
            "source": "FIELD_SURVEY",
            "assessment_status": "GROUND_VERIFIED",
            "rvi_score": 58.0,
            "i_sanitation": 0.55,
            "i_energy": 0.65,
            "i_education": 0.38,
            "i_marginalization": 0.48,
        },
    ]
    
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with history_file.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")

    monkeypatch.setattr("services.history.HISTORY_PATH", history_file)
    monkeypatch.setattr("services.history.get_history", lambda siruta: sorted([r for r in records if r["siruta"] == siruta], key=lambda x: x["observed_at"]))
    monkeypatch.setattr("routers.analytics.get_history", lambda siruta: sorted([r for r in records if r["siruta"] == siruta], key=lambda x: x["observed_at"]))


class TestHistoryEndpoint:
    """Tests for /uat/{siruta}/history endpoint."""

    @pytest.mark.asyncio
    async def test_history_returns_observations_with_history_file(self, client, mock_uat_data, mock_history):
        response = await client.get("/api/v1/radar/uat/240009/history")
        assert response.status_code == 200
        data = response.json()
        assert data["siruta"] == 240009
        assert data["count"] == 2
        assert len(data["observations"]) == 2
        
        # Check observations are sorted by observed_at
        obs = data["observations"]
        assert obs[0]["observed_at"] == "2022-06-20T10:00:00+00:00"
        assert obs[1]["observed_at"] == "2023-01-15T10:00:00+00:00"
        
        # Check source labels
        assert obs[0]["source"] == "SATELLITE_ESTIMATE"
        assert obs[1]["source"] == "FIELD_SURVEY"

    @pytest.mark.asyncio
    async def test_history_returns_current_data_when_no_history_file(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/uat/240010/history")
        assert response.status_code == 200
        data = response.json()
        assert data["siruta"] == 240010
        assert data["count"] == 1
        assert len(data["observations"]) == 1
        
        obs = data["observations"][0]
        assert obs["source"] == "CURRENT_DATASET"
        assert obs["rvi_score"] == 55.0
        assert obs["assessment_status"] == "ESTIMATED"

    @pytest.mark.asyncio
    async def test_history_unavailable_uat_returns_null_metrics(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/uat/240012/history")
        assert response.status_code == 200
        data = response.json()
        assert data["siruta"] == 240012
        assert data["count"] == 1
        
        obs = data["observations"][0]
        assert obs["assessment_status"] == "UNAVAILABLE"
        assert obs["rvi_score"] is None
        assert obs["i_sanitation"] is None
        assert obs["i_energy"] is None
        assert obs["i_education"] is None
        assert obs["i_marginalization"] is None

    @pytest.mark.asyncio
    async def test_history_returns_404_for_unknown_siruta(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/uat/999999/history")
        assert response.status_code == 404


class TestCompareEndpoint:
    """Tests for /compare endpoint."""

    @pytest.mark.asyncio
    async def test_compare_returns_baseline_and_deltas(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/compare?siruta=240009&siruta=240010&siruta=240011")
        assert response.status_code == 200
        data = response.json()
        
        assert data["baseline_siruta"] == 240009
        assert len(data["uats"]) == 3
        
        # Check baseline (first UAT)
        baseline = data["uats"][0]
        assert baseline["siruta"] == 240009
        assert baseline["delta_from_baseline"]["rvi_score"] == 0.0
        assert baseline["delta_from_baseline"]["i_sanitation"] == 0.0
        assert baseline["delta_from_baseline"]["i_energy"] == 0.0
        assert baseline["delta_from_baseline"]["i_education"] == 0.0
        assert baseline["delta_from_baseline"]["i_marginalization"] == 0.0
        
        # Check second UAT deltas (240010 vs 240009 baseline)
        uat2 = data["uats"][1]
        assert uat2["siruta"] == 240010
        assert uat2["delta_from_baseline"]["rvi_score"] == -7.5  # 55.0 - 62.5
        assert uat2["delta_from_baseline"]["i_sanitation"] == -0.1  # 0.6 - 0.7
        assert uat2["delta_from_baseline"]["i_energy"] == -0.1   # 0.7 - 0.8
        assert uat2["delta_from_baseline"]["i_education"] == -0.1  # 0.4 - 0.5
        assert uat2["delta_from_baseline"]["i_marginalization"] == -0.1  # 0.5 - 0.6
        
        # Check third UAT (240011 vs 240009 baseline)
        uat3 = data["uats"][2]
        assert uat3["siruta"] == 240011
        assert uat3["delta_from_baseline"]["rvi_score"] == -14.5  # 48.0 - 62.5
        assert uat3["delta_from_baseline"]["i_sanitation"] == -0.2  # 0.5 - 0.7
        assert uat3["delta_from_baseline"]["i_energy"] == -0.2   # 0.6 - 0.8
        assert uat3["delta_from_baseline"]["i_education"] == -0.2  # 0.3 - 0.5
        assert uat3["delta_from_baseline"]["i_marginalization"] == -0.2  # 0.4 - 0.6

    @pytest.mark.asyncio
    async def test_compare_with_unavailable_uat_returns_null_deltas(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/compare?siruta=240009&siruta=240012")
        assert response.status_code == 200
        data = response.json()
        
        assert len(data["uats"]) == 2
        
        # Check UNAVAILABLE UAT
        uat2 = data["uats"][1]
        assert uat2["siruta"] == 240012
        assert uat2["assessment_status"] == "UNAVAILABLE"
        assert uat2["delta_from_baseline"]["rvi_score"] is None
        assert uat2["delta_from_baseline"]["i_sanitation"] is None
        assert uat2["delta_from_baseline"]["i_energy"] is None
        assert uat2["delta_from_baseline"]["i_education"] is None
        assert uat2["delta_from_baseline"]["i_marginalization"] is None

    @pytest.mark.asyncio
    async def test_compare_requires_min_2_max_6_uats(self, client):
        # Less than 2
        response = await client.get("/api/v1/radar/compare?siruta=240009")
        assert response.status_code == 422
        
        # More than 6
        response = await client.get("/api/v1/radar/compare?siruta=240009&siruta=240010&siruta=240011&siruta=240012&siruta=240013&siruta=240014&siruta=240015")
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_compare_returns_404_for_unknown_siruta(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/compare?siruta=240009&siruta=999999")
        assert response.status_code == 404


class TestHistoryDataStructure:
    """Tests for history data structure integrity."""

    @pytest.mark.asyncio
    async def test_history_includes_all_metrics(self, client, mock_uat_data, mock_history):
        response = await client.get("/api/v1/radar/uat/240009/history")
        assert response.status_code == 200
        data = response.json()
        
        obs = data["observations"][0]
        required_fields = ["siruta", "uat_name", "county", "observed_at", "source", "assessment_status",
                          "rvi_score", "i_sanitation", "i_energy", "i_education", "i_marginalization"]
        for field in required_fields:
            assert field in obs, f"Missing field: {field}"

    @pytest.mark.asyncio
    async def test_compare_includes_all_metrics_and_deltas(self, client, mock_uat_data):
        response = await client.get("/api/v1/radar/compare?siruta=240009&siruta=240010")
        assert response.status_code == 200
        data = response.json()
        
        uat = data["uats"][0]
        required_fields = ["siruta", "uat_name", "county", "assessment_status",
                          "rvi_score", "i_sanitation", "i_energy", "i_education", "i_marginalization",
                          "delta_from_baseline"]
        for field in required_fields:
            assert field in uat, f"Missing field: {field}"
        
        # Check delta structure
        deltas = uat["delta_from_baseline"]
        for metric in ["rvi_score", "i_sanitation", "i_energy", "i_education", "i_marginalization"]:
            assert metric in deltas, f"Missing delta for: {metric}"