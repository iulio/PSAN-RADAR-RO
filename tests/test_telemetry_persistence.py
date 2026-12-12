"""Focused tests for durable telemetry storage and alert lifecycle APIs."""

from __future__ import annotations

import logging
from pathlib import Path
import sys

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import telemetry_engine


def _reset_runtime() -> None:
    """Reset process state without deleting the configured durable database."""
    telemetry_engine._engine = None
    telemetry_engine._engine_url = None
    telemetry_engine._schema_initialized = False
    telemetry_engine._state_restored = False
    telemetry_engine._assets_store = {
        key: dict(value) for key, value in telemetry_engine.INITIAL_ASSETS.items()
    }
    telemetry_engine._alerts_history.clear()
    telemetry_engine._alert_records.clear()


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(telemetry_engine.router)
    return app


@pytest.fixture
def telemetry_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database_path = tmp_path / "telemetry.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{database_path.as_posix()}")
    _reset_runtime()
    yield database_path
    _reset_runtime()


def _packet(**overrides) -> dict:
    packet = {
        "asset_id": "test-pv-240009",
        "siruta": 240009,
        "timestamp": "2026-12-05T01:00:00+02:00",
        "battery_soc_percent": 12.0,
        "pv_power_watts": 1500.0,
        "load_power_watts": 800.0,
        "temperature_celsius": 25.0,
    }
    packet.update(overrides)
    return packet


@pytest.mark.asyncio
async def test_asgi_ingest_replay_acknowledge_and_resolve(telemetry_database: Path):
    transport = httpx.ASGITransport(app=_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/telemetry/ingest", json=_packet())
        assert response.status_code == 200, response.text
        # Legacy ingest and alert fields remain available without persistence metadata.
        assert response.json()["status"] == "ingested"
        assert "id" not in response.json()["alert"]

        replay = await client.get(
            "/api/v1/telemetry/replay",
            params={"since": "2026-12-04T23:00:00Z", "siruta": 240009},
        )
        assert replay.status_code == 200, replay.text
        body = replay.json()
        assert len(body["readings"]) == 1
        assert len(body["alerts"]) == 1
        reading = body["readings"][0]
        assert reading["siruta"] == 240009
        assert reading["timestamp"] == _packet()["timestamp"]
        assert reading["status"] == "CRITICAL"
        alert = body["alerts"][0]
        assert alert["value"] == 12.0
        assert alert["acknowledged"] is False
        assert alert["resolved"] is False
        assert alert["status"] == "ACTIVE"

        acknowledged = await client.post(
            f"/api/v1/telemetry/alerts/{alert['id']}/acknowledge"
        )
        assert acknowledged.status_code == 200, acknowledged.text
        assert acknowledged.json()["acknowledged"] is True
        assert acknowledged.json()["acknowledged_at"] is not None
        assert acknowledged.json()["status"] == "ACKNOWLEDGED"

        resolved = await client.post(f"/api/v1/telemetry/alerts/{alert['id']}/resolve")
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["resolved"] is True
        assert resolved.json()["resolved_at"] is not None
        assert resolved.json()["status"] == "RESOLVED"

        summary = await client.get("/api/v1/telemetry/summary")
        assert summary.status_code == 200
        assert summary.json()["critical_alerts_count"] == 0
        assert summary.json()["active_alerts"] == []


def test_testclient_restores_assets_and_alert_history_after_restart(telemetry_database: Path):
    with TestClient(_app()) as client:
        response = client.post("/api/v1/telemetry/ingest", json=_packet())
        assert response.status_code == 200, response.text
        cumulative_kwh = response.json()["asset"]["cumulative_kwh"]

    _reset_runtime()  # Simulate a backend process restart; keep telemetry.db.
    with TestClient(_app()) as restarted_client:
        assets = restarted_client.get(
            "/api/v1/telemetry/assets", params={"siruta": 240009}
        )
        assert assets.status_code == 200, assets.text
        restored = next(item for item in assets.json() if item["asset_id"] == "test-pv-240009")
        assert restored["cumulative_kwh"] == cumulative_kwh
        assert restored["status"] == "CRITICAL"
        assert restored["siruta"] == 240009

        replay = restarted_client.get("/api/v1/telemetry/replay")
        assert replay.status_code == 200, replay.text
        assert len(replay.json()["readings"]) == 1
        assert len(replay.json()["alerts"]) == 1


def test_websocket_alert_payload_is_backward_compatible(telemetry_database: Path):
    expected_fields = set(telemetry_engine.TelemetryAlert.model_fields)
    with TestClient(_app()) as client:
        with client.websocket_connect("/api/v1/telemetry/ws") as websocket:
            response = client.post("/api/v1/telemetry/ingest", json=_packet())
            assert response.status_code == 200, response.text
            alert = websocket.receive_json()
    assert set(alert) == expected_fields
    assert alert["asset_id"] == "test-pv-240009"
    assert alert["siruta"] == 240009
    assert alert["battery_soc_percent"] == 12.0


@pytest.mark.asyncio
async def test_temporarily_unavailable_database_does_not_crash_ingestion(
    telemetry_database: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    blocking_file = tmp_path / "not-a-directory"
    blocking_file.write_text("blocks database parent creation", encoding="utf-8")
    monkeypatch.setenv(
        "DATABASE_URL",
        f"sqlite+aiosqlite:///{(blocking_file / 'telemetry.db').as_posix()}",
    )
    transport = httpx.ASGITransport(app=_app())
    with caplog.at_level(logging.ERROR, logger="telemetry_engine"):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/api/v1/telemetry/ingest", json=_packet())
            assert response.status_code == 200, response.text
            assert response.json()["status"] == "ingested"
            assets = await client.get("/api/v1/telemetry/assets")
            assert assets.status_code == 200
            assert any(item["asset_id"] == "test-pv-240009" for item in assets.json())
    assert "Telemetry database unavailable" in caplog.text
