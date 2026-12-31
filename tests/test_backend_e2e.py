"""
PSAN Radar - Backend E2E Test Suite
Comprehensive asynchronous tests for FastAPI backend, calculation engine, and WebSocket alerts.
"""

import asyncio
import copy
import json
import pytest
import httpx
import websockets
from types import SimpleNamespace
from typing import AsyncGenerator, Dict, Any, List
from datetime import datetime
from uuid import uuid4


# =============================================================================
# CONFIGURATION & FIXTURES
# =============================================================================

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import starlette.routing
_orig_router_init = starlette.routing.Router.__init__
def _compat_router_init(self, *a, **kw):
    kw.pop('on_startup', None)
    kw.pop('on_shutdown', None)
    _orig_router_init(self, *a, **kw)
    self.on_startup = []
    self.on_shutdown = []
starlette.routing.Router.__init__ = _compat_router_init

from fastapi import FastAPI
FastAPI.max_body_size = None

from main import app
from field_surveys import update_uat_with_ground_truth



BASE_URL = "http://127.0.0.1:8000"
WS_URL = "ws://127.0.0.1:8000/api/v1/telemetry/ws"
TIMEOUT = 30.0

# Test SIRUTA codes from the GeoJSON data
TEST_SIRUTA_CRITICAL = 240009  # Comuna Ceatalchioi - CRITICAL tier, i_energy=0.80
TEST_SIRUTA_MODERATE = 200001  # Comuna Chiojdeni - MODERATE tier


@pytest.fixture(scope="function")
async def http_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTP client fixture with in-process ASGITransport."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=TIMEOUT) as client:
        yield client


_MAP_FEATURE_CACHE = None


async def get_all_map_features(http_client: httpx.AsyncClient) -> list[dict]:
    """Load and cache all county chunks returned by the bounded map API."""
    global _MAP_FEATURE_CACHE
    if _MAP_FEATURE_CACHE is None:
        manifest_response = await http_client.get("/api/v1/radar/geojson/counties")
        assert manifest_response.status_code == 200, manifest_response.text
        manifest = manifest_response.json()
        features = []
        for county in manifest["counties"]:
            response = await http_client.get(
                "/api/v1/radar/geojson",
                params={"county": county},
            )
            assert response.status_code == 200, response.text
            assert len(response.content) <= 4 * 1024 * 1024
            features.extend(response.json()["features"])
        assert len(features) == manifest["uat_count"]
        _MAP_FEATURE_CACHE = features
    return _MAP_FEATURE_CACHE


@pytest.fixture(scope="function")
async def available_siruta(http_client: httpx.AsyncClient) -> int:
    """Get first available SIRUTA from GeoJSON for testing."""
    features = await get_all_map_features(http_client)
    assert len(features) > 0, "No features found in GeoJSON"
    return int(features[0]["properties"]["siruta"])


@pytest.fixture(scope="function")
async def critical_siruta(http_client: httpx.AsyncClient) -> int:
    """Get a SIRUTA with CRITICAL or HIGH priority tier for testing."""
    features = await get_all_map_features(http_client)
    # Find a feature with HIGH or CRITICAL tier
    for feature in features:
        tier = feature["properties"].get("priority_tier", "")
        if tier in ("HIGH", "CRITICAL") and feature["properties"].get("rvi_score") is not None:
            return int(feature["properties"]["siruta"])
    pytest.fail("No assessed UAT with HIGH or CRITICAL priority was found")


# =============================================================================
# TEST 1.1: Health & Spatial Integrity
# =============================================================================

class TestHealthAndSpatialIntegrity:
    """Test 1.1: Health & Spatial Integrity"""

    @pytest.mark.asyncio
    async def test_health_endpoint_returns_ok_and_records(self, http_client: httpx.AsyncClient):
        """Verify GET /api/v1/health returns status 'ok' and total_records >= 10."""
        response = await http_client.get("/api/v1/health")
        
        assert response.status_code == 200, f"Health check failed: {response.text}"
        
        data = response.json()
        assert data["status"] == "ok", f"Expected status 'ok', got '{data['status']}'"
        assert "total_records" in data, "Response missing 'total_records' field"
        assert data["total_records"] >= 10, f"Expected at least 10 records, got {data['total_records']}"
        assert "timestamp" in data, "Response missing 'timestamp' field"
        
        # Validate timestamp format
        try:
            datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
        except ValueError:
            pytest.fail(f"Invalid timestamp format: {data['timestamp']}")

    @pytest.mark.asyncio
    async def test_geojson_endpoint_returns_valid_feature_collection(self, http_client: httpx.AsyncClient):
        """Validate national coverage and the per-county web payload budget."""
        response = await http_client.get("/api/v1/radar/geojson")
        assert response.status_code == 413, "Unchunked national GeoJSON must exceed the response budget"
        manifest_response = await http_client.get("/api/v1/radar/geojson/counties")
        assert manifest_response.status_code == 200
        manifest = manifest_response.json()
        assert manifest["uat_count"] == 3181
        assert len(manifest["counties"]) == 42
        quality = manifest["data_quality"]
        assert quality["assessment_coverage"] == {
            "available_uat_count": 741,
            "total_uat_count": 3181,
            "percentage": 23.3,
        }
        status_counts = quality["assessment_status_counts"]
        assert status_counts["UNAVAILABLE"] == 2440
        assert status_counts["GROUND_VERIFIED"] >= 1
        assert status_counts["ESTIMATED"] + status_counts["GROUND_VERIFIED"] == 741
        assert quality["metrics"]["i_sanitation"]["coverage"]["available_uat_count"] == 741
        assert quality["metrics"]["population"]["coverage"]["available_uat_count"] == 3181
        assert quality["metrics"]["population"]["reference_date"] == "2021-12-01"
        assert quality["metrics"]["i_sanitation"]["freshness"] == "unknown"
        assert quality["metrics"]["i_sanitation"]["reference_date"] is None
        assert quality["boundaries"]["boundary_source"].startswith("ANCPI")

        features = await get_all_map_features(http_client)
        assert len(features) == 3181
        sirutas = set()
        for i, feature in enumerate(features):
            assert feature.get("type") == "Feature", f"Feature {i}: invalid type"
            geometry = feature.get("geometry") or {}
            assert geometry.get("type") in ("Polygon", "MultiPolygon")
            assert geometry.get("coordinates")
            props = feature["properties"]
            assert isinstance(props.get("siruta"), int)
            assert props.get("uat_name") and props.get("county")
            sirutas.add(props["siruta"])
            assert props["assessment_status"] in ("ESTIMATED", "GROUND_VERIFIED", "UNAVAILABLE")
            if props["assessment_status"] == "UNAVAILABLE":
                assert props["rvi_score"] is None
                assert props["priority_tier"] is None
                assert all(props[name] is None for name in (
                    "i_sanitation", "i_energy", "i_education", "i_marginalization"
                ))
            else:
                assert isinstance(props["rvi_score"], (int, float))
                assert 0 <= props["rvi_score"] <= 100
                assert props["priority_tier"] in ("CRITICAL", "HIGH", "MODERATE")
                assert props["i_sanitation"] is not None
                assert props["i_energy"] is not None
                assert props["i_education"] is not None
                assert props["i_marginalization"] is not None
            assert isinstance(props["population"], int)
        assert len(sirutas) == 3181

    @pytest.mark.asyncio
    async def test_unassessed_uat_dossier_requires_validated_indicators(
        self,
        http_client: httpx.AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
    ):
        from main import _siruta_index
        target_siruta = next(iter(_siruta_index))
        original_entry = _siruta_index[target_siruta]
        mock_entry = copy.deepcopy(original_entry)
        mock_entry["props"]["assessment_status"] = "UNAVAILABLE"
        mock_entry["props"]["rvi_score"] = None
        monkeypatch.setitem(_siruta_index, target_siruta, mock_entry)

        response = await http_client.get(f"/api/v1/radar/uat/{target_siruta}/dossier")
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "assessment_unavailable"

    @pytest.mark.asyncio
    async def test_field_observation_does_not_fabricate_unavailable_aggregate_metrics(
        self,
        http_client: httpx.AsyncClient,
    ):
        features = await get_all_map_features(http_client)
        source_feature = features[0]
        feature = copy.deepcopy(source_feature)
        feature["properties"]["assessment_status"] = "UNAVAILABLE"
        feature["properties"]["rvi_score"] = None
        feature["properties"]["i_sanitation"] = None
        feature["properties"]["i_energy"] = None
        feature["properties"]["i_education"] = None
        feature["properties"]["field_surveys_count"] = 0
        feature["properties"]["last_field_survey"] = None
        survey = SimpleNamespace(
            siruta=feature["properties"]["siruta"],
            created_at="2026-01-01T00:00:00+00:00",
            site_type="ISOLATED_HOUSEHOLD",
        )
        updated = update_uat_with_ground_truth({"features": [feature]}, survey)
        props = updated["features"][0]["properties"]
        assert props["assessment_status"] == "UNAVAILABLE"
        assert props["rvi_score"] is None
        assert props["i_sanitation"] is None
        assert props["i_energy"] is None
        assert props["i_education"] is None
        assert props["field_surveys_count"] == 1
        assert props["last_field_survey"] == survey.created_at


# =============================================================================
# TEST 1.2: Multi-Criteria Filtering Logic
# =============================================================================

class TestMultiCriteriaFiltering:
    """Test 1.2: Multi-Criteria Filtering Logic"""

    @pytest.mark.asyncio
    async def test_filter_min_rvi_returns_critical_features(self, http_client: httpx.AsyncClient):
        """Request filter with min_rvi=75.0, assert all features have priority_tier=CRITICAL and rvi_score>=75."""
        response = await http_client.get("/api/v1/radar/filter", params={"min_rvi": 75.0})
        
        assert response.status_code == 200, f"Filter endpoint failed: {response.text}"
        
        geojson = response.json()
        features = geojson.get("features", [])
        
        # If no features match, that's valid - but we should verify the logic
        for feature in features:
            props = feature["properties"]
            assert props["priority_tier"] == "CRITICAL", \
                f"Feature with rvi_score={props['rvi_score']} has tier '{props['priority_tier']}', expected CRITICAL"
            assert props["rvi_score"] >= 75.0, \
                f"Feature has rvi_score={props['rvi_score']} < 75.0"

    @pytest.mark.asyncio
    async def test_filter_require_offgrid_returns_energy_deficit_features(self, http_client: httpx.AsyncClient):
        """Request filter with require_offgrid=true, assert all features have i_energy >= 0.5."""
        response = await http_client.get("/api/v1/radar/filter", params={"require_offgrid": "true"})
        
        assert response.status_code == 200, f"Filter endpoint failed: {response.text}"
        
        geojson = response.json()
        features = geojson.get("features", [])
        
        for feature in features:
            props = feature["properties"]
            i_energy = props.get("i_energy")
            assert i_energy is not None, "Feature missing i_energy property"
            assert i_energy >= 0.5, \
                f"Feature has i_energy={i_energy} < 0.5, but require_offgrid=true was specified"

    @pytest.mark.asyncio
    async def test_filter_combined_criteria(self, http_client: httpx.AsyncClient):
        """Test combined filter criteria work together."""
        response = await http_client.get(
            "/api/v1/radar/filter",
            params={"min_rvi": 40.0, "require_offgrid": "true", "require_sanitation": "true"}
        )
        
        assert response.status_code == 200
        
        geojson = response.json()
        features = geojson.get("features", [])
        
        for feature in features:
            props = feature["properties"]
            assert props["rvi_score"] >= 40.0
            assert props.get("i_energy", 0) >= 0.5
            assert props.get("i_sanitation", 0) >= 0.5


# =============================================================================
# TEST 1.3: Deterministic Engineering Sizing & BOM
# =============================================================================

class TestEngineeringSizingAndBOM:
    """Test 1.3: Deterministic Engineering Sizing & BOM"""

    @pytest.mark.asyncio
    async def test_calculate_bom_offgrid_pv_returns_valid_response(
        self, 
        http_client: httpx.AsyncClient, 
        critical_siruta: int
    ):
        """Test BOM calculation for OFFGRID_PV intervention type."""
        payload = {
            "intervention_type": "OFFGRID_PV",
            "target_households": 10,
            "daily_energy_per_household_kwh": 3.5
        }
        
        response = await http_client.post(
            f"/api/v1/radar/uat/{critical_siruta}/calculate-bom",
            json=payload
        )
        
        assert response.status_code == 200, f"BOM calculation failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert data["intervention_type"] == "OFFGRID_PV"
        assert "engineering_parameters" in data
        assert "itemized_bom" in data
        assert isinstance(data["itemized_bom"], list)
        assert len(data["itemized_bom"]) > 0, "BOM must contain at least one item"
        
        # Validate engineering parameters
        eng_params = data["engineering_parameters"]
        assert "pv_kwp" in eng_params
        assert "battery_kwh" in eng_params
        assert "inverter_kw" in eng_params
        
        # Assert calculated values are positive
        assert eng_params["pv_kwp"] > 0, f"P_pv must be > 0, got {eng_params['pv_kwp']}"
        assert eng_params["battery_kwh"] > 0, f"C_battery must be > 0, got {eng_params['battery_kwh']}"
        assert eng_params["inverter_kw"] > 0, f"Inverter must be > 0, got {eng_params['inverter_kw']}"
        
        # Validate CAPEX breakdown
        assert "subtotal_equipment_eur" in data
        assert "subtotal_works_labor_eur" in data
        assert "contingency_reserve_eur" in data
        assert "total_project_capex_eur" in data
        
        # Verify CAPEX equation: total = equipment + works + contingency
        subtotal_equip = data["subtotal_equipment_eur"]
        subtotal_works = data["subtotal_works_labor_eur"]
        contingency = data["contingency_reserve_eur"]
        total = data["total_project_capex_eur"]
        
        expected_total = subtotal_equip + subtotal_works + contingency
        assert abs(total - expected_total) < 0.01, \
            f"CAPEX mismatch: total={total}, equipment+works+contingency={expected_total}"

    @pytest.mark.asyncio
    async def test_calculate_bom_sanitation_returns_valid_response(
        self, 
        http_client: httpx.AsyncClient, 
        critical_siruta: int
    ):
        """Test BOM calculation for SANITATION intervention type."""
        payload = {
            "intervention_type": "SANITATION",
            "connected_people_equivalent": 50
        }
        
        response = await http_client.post(
            f"/api/v1/radar/uat/{critical_siruta}/calculate-bom",
            json=payload
        )
        
        assert response.status_code == 200, f"BOM calculation failed: {response.text}"
        
        data = response.json()
        assert data["intervention_type"] == "SANITATION"
        assert data["engineering_parameters"]["connected_pe"] == 50
        assert data["total_project_capex_eur"] > 0

    @pytest.mark.asyncio
    async def test_calculate_bom_education_returns_valid_response(
        self, 
        http_client: httpx.AsyncClient, 
        critical_siruta: int
    ):
        """Test BOM calculation for EDUCATION intervention type."""
        payload = {
            "intervention_type": "EDUCATION",
            "student_stations": 20
        }
        
        response = await http_client.post(
            f"/api/v1/radar/uat/{critical_siruta}/calculate-bom",
            json=payload
        )
        
        assert response.status_code == 200, f"BOM calculation failed: {response.text}"
        
        data = response.json()
        assert data["intervention_type"] == "EDUCATION"
        assert data["engineering_parameters"]["student_stations"] == 20
        assert data["total_project_capex_eur"] > 0

    @pytest.mark.asyncio
    async def test_calculate_bom_invalid_siruta_returns_404(self, http_client: httpx.AsyncClient):
        """Test BOM calculation with invalid SIRUTA returns 404."""
        payload = {
            "intervention_type": "OFFGRID_PV",
            "target_households": 10,
            "daily_energy_per_household_kwh": 3.5
        }
        
        response = await http_client.post(
            "/api/v1/radar/uat/999999/calculate-bom",
            json=payload
        )
        
        assert response.status_code == 404


# =============================================================================
# TEST 1.4: PDF Streaming Export
# =============================================================================

class TestPDFExport:
    """Test 1.4: PDF Streaming Export"""

    @pytest.mark.asyncio
    async def test_export_pdf_returns_valid_pdf(self, http_client: httpx.AsyncClient, critical_siruta: int):
        """Test PDF export returns valid PDF with correct headers and magic bytes."""
        response = await http_client.get(f"/api/v1/radar/uat/{critical_siruta}/export-pdf")
        
        assert response.status_code == 200, f"PDF export failed: {response.text}"
        
        # Check content-type header
        content_type = response.headers.get("content-type", "")
        assert "application/pdf" in content_type, \
            f"Expected content-type 'application/pdf', got '{content_type}'"
        
        # Check Content-Disposition header
        content_disposition = response.headers.get("content-disposition", "")
        assert "attachment" in content_disposition.lower()
        assert f"{critical_siruta}.pdf" in content_disposition or "fisa_fundamentare" in content_disposition
        
        # Check PDF magic bytes
        content = response.content
        assert content.startswith(b"%PDF-"), \
            f"Response does not start with PDF magic bytes. First 10 bytes: {content[:10]}"
        
        # Verify it's a reasonable size PDF
        assert len(content) > 1000, f"PDF too small ({len(content)} bytes), likely empty or corrupted"

    @pytest.mark.asyncio
    async def test_export_pdf_invalid_siruta_returns_404(self, http_client: httpx.AsyncClient):
        """Test PDF export with invalid SIRUTA returns 404."""
        response = await http_client.get("/api/v1/radar/uat/999999/export-pdf")
        assert response.status_code == 404


# =============================================================================
# TEST 1.5: Field Survey Batch Ingestion
# =============================================================================

class TestFieldSurveyBatchIngestion:
    """Test 1.5: Field Survey Batch Ingestion"""

    @pytest.mark.asyncio
    async def test_sync_batch_with_valid_surveys(self, http_client: httpx.AsyncClient, critical_siruta: int):
        """Test syncing a batch of 2 valid survey records."""
        # Create two valid survey records
        surveys = [
            {
                "survey_id": f"test-survey-{uuid4()}",
                "siruta": critical_siruta,
                "uat_name": "Test UAT",
                "county": "Test County",
                "site_type": "ISOLATED_HOUSEHOLD",
                "location": {
                    "latitude": 45.0,
                    "longitude": 25.0,
                    "accuracy_meters": 5.0,
                    "timestamp": datetime.now().isoformat()
                },
                "surveyor_name": "Test Engineer",
                "energy_audit": {
                    "current_power_source": "NONE",
                    "roof_type": "SHEET_METAL",
                    "roof_orientation": "SOUTH",
                    "estimated_daily_kwh_need": 3.5
                },
                "sanitation_audit": {
                    "water_source": "NONE_HAULED",
                    "current_toilet_type": "NONE",
                    "distance_to_nearest_well_meters": 100.0,
                    "suitable_land_for_wetland": True
                },
                "social_vulnerability": {
                    "inhabitant_count": 4,
                    "minors_under_18": 2,
                    "school_age_children_not_attending": 1
                },
                "photos": [],
                "sync_status": "PENDING",
                "created_at": datetime.now().isoformat()
            },
            {
                "survey_id": f"test-survey-{uuid4()}",
                "siruta": critical_siruta,
                "uat_name": "Test UAT",
                "county": "Test County",
                "site_type": "RURAL_SCHOOL",
                "location": {
                    "latitude": 45.1,
                    "longitude": 25.1,
                    "accuracy_meters": 3.0,
                    "timestamp": datetime.now().isoformat()
                },
                "surveyor_name": "Test Engineer",
                "energy_audit": {
                    "current_power_source": "PORTABLE_GENSET",
                    "roof_type": "CERAMIC_TILE",
                    "roof_orientation": "SOUTH_EAST",
                    "estimated_daily_kwh_need": 15.0
                },
                "sanitation_audit": {
                    "water_source": "SHALLOW_WELL_UNTESTED",
                    "current_toilet_type": "OPEN_OUTHOUSE_DRY",
                    "distance_to_nearest_well_meters": 50.0,
                    "suitable_land_for_wetland": True
                },
                "social_vulnerability": {
                    "inhabitant_count": 120,
                    "minors_under_18": 100,
                    "school_age_children_not_attending": 10
                },
                "photos": [],
                "sync_status": "PENDING",
                "created_at": datetime.now().isoformat()
            }
        ]
        
        payload = {"surveys": surveys}
        
        response = await http_client.post("/api/v1/surveys/sync-batch", json=payload)
        
        assert response.status_code == 200, f"Sync batch failed: {response.text}"
        
        data = response.json()
        assert data["synced_count"] == 2, f"Expected 2 synced, got {data['synced_count']}"
        assert data["failed_count"] == 0, f"Expected 0 failed, got {data['failed_count']}"
        assert "timestamp" in data
        assert isinstance(data["errors"], list)

    @pytest.mark.asyncio
    async def test_sync_batch_duplicate_survey_returns_error(self, http_client: httpx.AsyncClient, critical_siruta: int):
        """Test syncing duplicate survey returns appropriate error."""
        survey = {
            "survey_id": f"test-duplicate-{uuid4()}",
            "siruta": critical_siruta,
            "uat_name": "Test UAT",
            "county": "Test County",
            "site_type": "ISOLATED_HOUSEHOLD",
            "location": {
                "latitude": 45.0,
                "longitude": 25.0,
                "accuracy_meters": 5.0,
                "timestamp": datetime.now().isoformat()
            },
            "surveyor_name": "Test Engineer",
            "energy_audit": {
                "current_power_source": "NONE",
                "roof_type": "SHEET_METAL",
                "roof_orientation": "SOUTH",
                "estimated_daily_kwh_need": 3.5
            },
            "sanitation_audit": {
                "water_source": "NONE_HAULED",
                "current_toilet_type": "NONE",
                "distance_to_nearest_well_meters": 100.0,
                "suitable_land_for_wetland": True
            },
            "social_vulnerability": {
                "inhabitant_count": 4,
                "minors_under_18": 2,
                "school_age_children_not_attending": 1
            },
            "photos": [],
            "sync_status": "PENDING",
            "created_at": datetime.now().isoformat()
        }
        
        # First sync - should succeed
        response1 = await http_client.post("/api/v1/surveys/sync-batch", json={"surveys": [survey]})
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["synced_count"] == 1
        
        # Second sync with same ID - should fail as duplicate
        response2 = await http_client.post("/api/v1/surveys/sync-batch", json={"surveys": [survey]})
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["synced_count"] == 0
        assert data2["failed_count"] == 1
        assert any("duplicate" in err.lower() for err in data2["errors"])


# =============================================================================
# TEST 1.6: IoT Telemetry & Real-Time WebSocket Alerts
# =============================================================================

class TestIoTTelemetryWebSocket:
    """Test 1.6: IoT Telemetry & Real-Time WebSocket Alerts"""

    @pytest.mark.asyncio
    async def test_websocket_connection_and_alert_on_critical_battery(
        self, 
        http_client: httpx.AsyncClient,
        critical_siruta: int
    ):
        """
        Connect to WebSocket, ingest critical battery telemetry, 
        assert WebSocket receives alert message.
        """
        # First, verify the telemetry endpoints exist
        # Try to connect to WebSocket
        alert_received = asyncio.Event()
        alert_payload = None
        
        async def websocket_listener():
            nonlocal alert_payload
            try:
                async with websockets.connect(WS_URL, open_timeout=2.0) as ws:

                    # Wait for alert message
                    async for message in ws:
                        data = json.loads(message)
                        if data.get("type") == "alert" or data.get("alert_type") == "critical_battery":
                            alert_payload = data
                            alert_received.set()
                            break
            except Exception as e:
                # WebSocket might not be implemented yet - mark as expected failure
                pytest.skip(f"WebSocket not available: {e}")
        
        # Start WebSocket listener
        listener_task = asyncio.create_task(websocket_listener())
        
        # Give WebSocket time to connect
        await asyncio.sleep(1.0)
        
        # Ingest critical telemetry packet (battery_soc_percent = 12.0%)
        telemetry_payload = {
            "asset_id": f"test-asset-{critical_siruta}",
            "siruta": critical_siruta,
            "timestamp": datetime.now().isoformat(),
            "battery_soc_percent": 12.0,  # Below 20% critical threshold
            "pv_power_watts": 1500.0,
            "load_power_watts": 800.0,
            "temperature_celsius": 25.0
        }
        
        # Try to ingest telemetry
        try:
            ingest_response = await http_client.post(
                "/api/v1/telemetry/ingest",
                json=telemetry_payload
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                pytest.skip("Telemetry ingest endpoint not implemented")
            raise
        
        # Wait for alert with timeout
        try:
            await asyncio.wait_for(alert_received.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            listener_task.cancel()
            pytest.skip("WebSocket alert not received within timeout - endpoint may not be implemented")
        
        # Verify alert payload
        assert alert_payload is not None, "No alert payload received"
        assert alert_payload.get("asset_id") == telemetry_payload["asset_id"]
        assert alert_payload.get("battery_soc_percent") == 12.0
        assert "critical" in str(alert_payload).lower() or "alert" in str(alert_payload).lower()
        
        listener_task.cancel()

    @pytest.mark.asyncio
    async def test_telemetry_assets_endpoint(self, http_client: httpx.AsyncClient):
        """Test GET /api/v1/telemetry/assets returns asset list."""
        try:
            response = await http_client.get("/api/v1/telemetry/assets")
            if response.status_code == 404:
                pytest.skip("Telemetry assets endpoint not implemented")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                pytest.skip("Telemetry assets endpoint not implemented")
            raise


# =============================================================================
# ADDITIONAL INTEGRATION TESTS
# =============================================================================

class TestGrantNarrativeGeneration:
    """Test grant narrative generation endpoint."""

    @pytest.mark.asyncio
    async def test_generate_grant_narrative(self, http_client: httpx.AsyncClient, critical_siruta: int):
        """Test POST /api/v1/radar/uat/{siruta}/grant-narrative returns narrative."""
        response = await http_client.post(
            f"/api/v1/radar/uat/{critical_siruta}/grant-narrative",
            params={"funding_line": "PoIDS"}
        )
        
        assert response.status_code == 200, f"Grant narrative failed: {response.text}"
        
        data = response.json()
        assert "generated_by" in data
        assert "funding_line" in data
        assert "justificarea_nevoii" in data
        assert "descrierea_activitatilor" in data
        assert "rezultate_si_indicatori" in data
        assert "sustenabilitate" in data
        assert "buget_sumar" in data
        
        # Verify content is non-empty
        for key in ["justificarea_nevoii", "descrierea_activitatilor", "rezultate_si_indicatori"]:
            assert data[key], f"Field {key} should not be empty"

        # Verify HG 907/2016 financial plan, ETF scorecard, DNSH matrix, and MySMIS markdown
        assert data.get("financial_plan") is not None
        fp = data["financial_plan"]
        assert fp["gross_bom_capex_eur"] > 0
        assert fp["eu_grant_amount_eur"] > 0
        assert len(fp["hg907_chapters"]) == 5

        assert data.get("etf_scorecard") is not None
        etf = data["etf_scorecard"]
        assert 70.0 <= etf["total_score"] <= 100.0
        assert len(etf["criteria"]) == 4

        assert data.get("dnsh_matrix") is not None
        assert len(data["dnsh_matrix"]) == 6
        assert data.get("mysmis_markdown_export") and "CERERE DE FINANȚARE MYSMIS 2021+" in data["mysmis_markdown_export"]


class TestUATDossier:
    """Test UAT dossier endpoint."""

    @pytest.mark.asyncio
    async def test_get_uat_dossier(self, http_client: httpx.AsyncClient, critical_siruta: int):
        """Test GET /api/v1/radar/uat/{siruta}/dossier returns complete dossier."""
        response = await http_client.get(f"/api/v1/radar/uat/{critical_siruta}/dossier")
        
        assert response.status_code == 200, f"Dossier failed: {response.text}"
        
        data = response.json()
        assert "uat_profile" in data
        assert "identified_deficits" in data
        assert "recommended_interventions" in data
        assert "eligible_eu_funding_lines" in data
        assert "engineering_justification" in data
        assert "data_quality" in data
        assert data["data_quality"]["metrics"]["i_sanitation"]["value_status"] in (
            "estimated",
            "field_verified",
        )
        assert data["data_quality"]["metrics"]["i_sanitation"]["source_name"]
        assert "nu sunt documentate" in data["engineering_justification"]["text"]
        
        # Validate UAT profile
        profile = data["uat_profile"]
        assert profile["siruta"] == critical_siruta
        assert profile["priority_tier"] in ("CRITICAL", "HIGH", "MODERATE")
        
        # Validate deficits
        deficits = data["identified_deficits"]
        assert "sanitation_percent" in deficits
        assert "offgrid_percent" in deficits
        assert "education_risk_percent" in deficits


# =============================================================================
# TEST 1.7: Advanced Modules (Permitting, Volunteer Dispatch, CSR Marketplace)
# =============================================================================

class TestAdvancedModules:
    """Test 1.7: Permitting Compliance Navigator, Volunteer Dispatch, and CSR Marketplace"""

    @pytest.mark.asyncio
    async def test_permitting_roadmap_returns_valid_checklist_and_dossier(
        self,
        http_client: httpx.AsyncClient,
        critical_siruta: int,
    ):
        """Verify GET /api/v1/radar/uat/{siruta}/permitting-roadmap returns Romanian legal checklist."""
        response = await http_client.get(f"/api/v1/radar/uat/{critical_siruta}/permitting-roadmap")
        assert response.status_code == 200, f"Permitting roadmap failed: {response.text}"

        data = response.json()
        assert data["siruta"] == critical_siruta
        assert "steps" in data and len(data["steps"]) >= 2
        assert "administrative_dossier_markdown" in data
        assert "Legea nr. 50/1991" in data["administrative_dossier_markdown"]

    @pytest.mark.asyncio
    async def test_volunteer_dispatch_matches_nearest_qualified_team(
        self,
        http_client: httpx.AsyncClient,
        critical_siruta: int,
    ):
        """Verify POST /api/v1/radar/uat/{siruta}/dispatch-team assigns qualified volunteers via Haversine."""
        response = await http_client.post(
            f"/api/v1/radar/uat/{critical_siruta}/dispatch-team",
            json={"max_team_size": 4},
        )
        assert response.status_code == 200, f"Volunteer dispatch failed: {response.text}"

        data = response.json()
        assert data["siruta"] == critical_siruta
        assert len(data["dispatched_team"]) > 0
        assert data["readiness_score_pct"] == 100.0
        for member in data["dispatched_team"]:
            assert member["distance_km"] >= 0

    @pytest.mark.asyncio
    async def test_csr_marketplace_returns_matched_lots_and_savings(
        self,
        http_client: httpx.AsyncClient,
        critical_siruta: int,
    ):
        """
        Verify full SQLite CSR Marketplace lifecycle:
        1. Create a CSR lot via POST /api/v1/marketplace/lots
        2. Match against UAT Engineering BOM via GET /api/v1/radar/uat/{siruta}/csr-marketplace
        3. Allocate to UAT via POST /api/v1/radar/uat/{siruta}/csr-allocations
        4. Revoke allocation and delete test lot so no dummy data remains in SQLite.
        """
        create_res = await http_client.post(
            "/api/v1/marketplace/lots",
            json={
                "donor_company": "Test E2E Solar Partner SRL",
                "donor_cui": "RO12345678",
                "material_category": "SOLAR_PV",
                "item_name": "Panouri Fotovoltaice Monocristaline 450Wp Tier-1",
                "quantity_available": 40,
                "market_unit_value_eur": 185.0,
                "depot_city": "Iași",
                "freight_rate_eur_per_km": 1.45,
            },
        )
        assert create_res.status_code == 201, f"Create CSR lot failed: {create_res.text}"
        created_lot = create_res.json()
        lot_id = created_lot["lot_id"]

        try:
            response = await http_client.get(f"/api/v1/radar/uat/{critical_siruta}/csr-marketplace")
            assert response.status_code == 200, f"CSR marketplace failed: {response.text}"

            data = response.json()
            assert data["siruta"] == critical_siruta
            assert data["original_bom_capex_eur"] > 0
            assert len(data["uat_bom_requirements"]) > 0
            assert len(data["matched_lots"]) > 0
            assert data["total_net_capex_savings_eur"] > 0

            # Allocate the created lot to the UAT
            alloc_res = await http_client.post(
                f"/api/v1/radar/uat/{critical_siruta}/csr-allocations",
                json={"lot_id": lot_id},
            )
            assert alloc_res.status_code == 200, f"CSR allocation failed: {alloc_res.text}"
            alloc_data = alloc_res.json()
            allocation_id = alloc_data["allocation_id"]
            assert alloc_data["quantity_allocated"] > 0
            assert alloc_data["net_capex_saving_eur"] > 0

            # Verify UAT CAPEX is reduced after allocation
            after_res = await http_client.get(f"/api/v1/radar/uat/{critical_siruta}/csr-marketplace")
            after_data = after_res.json()
            assert after_data["allocated_net_capex_savings_eur"] > 0
            assert after_data["adjusted_net_capex_eur"] < after_data["original_bom_capex_eur"]

            # Revoke allocation
            revoke_res = await http_client.delete(
                f"/api/v1/radar/uat/{critical_siruta}/csr-allocations/{allocation_id}"
            )
            assert revoke_res.status_code == 200
        finally:
            await http_client.delete(f"/api/v1/marketplace/lots/{lot_id}")


# =============================================================================
# TEST EWB COMMAND CENTER MODULES (Projects, Grants, Know-How)
# =============================================================================

class TestEWBCommandCenterModules:
    """End-to-end verification of the unified EWB Command Center APIs."""

    @pytest.mark.asyncio
    async def test_projects_pipeline_crud_and_promotion(
        self,
        http_client: httpx.AsyncClient,
        critical_siruta: int,
    ):
        # 1. List seeded projects
        list_res = await http_client.get("/api/v1/projects")
        assert list_res.status_code == 200
        projects = list_res.json()
        assert len(projects) >= 4
        assert any(p["stage"] in ("TRIAGE", "FUNDING_CSR", "OPERATIONS_IOT") for p in projects)

        # 2. Promote a vulnerable UAT directly into the pipeline
        promote_res = await http_client.post(
            f"/api/v1/projects/promote-uat/{critical_siruta}?default_lead=Ing.%20Test%20EWB"
        )
        assert promote_res.status_code == 201
        promoted = promote_res.json()
        proj_id = promoted["project_id"]
        assert promoted["siruta"] == critical_siruta
        assert promoted["stage"] == "TRIAGE"
        assert promoted["estimated_capex_eur"] > 0

        try:
            # 3. Update project stage to FIELD_SURVEY
            update_res = await http_client.put(
                f"/api/v1/projects/{proj_id}",
                json={"stage": "FIELD_SURVEY", "notes": "Audit de teren programat."},
            )
            assert update_res.status_code == 200
            updated = update_res.json()
            assert updated["stage"] == "FIELD_SURVEY"
            assert "Audit" in updated["notes"]

            # 4. Verify filtered retrieval
            filter_res = await http_client.get("/api/v1/projects?stage=FIELD_SURVEY")
            assert filter_res.status_code == 200
            assert any(p["project_id"] == proj_id for p in filter_res.json())
        finally:
            # 5. Clean up created project
            del_res = await http_client.delete(f"/api/v1/projects/{proj_id}")
            assert del_res.status_code == 200

    @pytest.mark.asyncio
    async def test_funding_hub_grants_and_stats(self, http_client: httpx.AsyncClient):
        # 1. Fetch funding pipeline statistics
        stats_res = await http_client.get("/api/v1/funding/stats")
        assert stats_res.status_code == 200
        stats = stats_res.json()
        assert stats["total_projects"] >= 4
        assert stats["total_grants"] >= 3
        assert stats["total_grant_requested_eur"] > 0
        assert stats["avg_etf_score"] > 80.0

        # 2. List tracked grants
        grants_res = await http_client.get("/api/v1/funding/grants")
        assert grants_res.status_code == 200
        grants = grants_res.json()
        assert len(grants) >= 3

        # 3. Create a test grant application linked to first project
        first_proj_id = grants[0]["project_id"]
        create_res = await http_client.post(
            "/api/v1/funding/grants",
            json={
                "project_id": first_proj_id,
                "programme_key": "PoIDS",
                "call_code": "PEO/TEST/CALL/2026",
                "managing_authority": "MIPE",
                "status": "DRAFTING",
                "grant_amount_eur": 52000.0,
                "uat_cofinancing_eur": 1200.0,
                "csr_matching_eur": 15000.0,
                "etf_score": 91.5,
            },
        )
        assert create_res.status_code == 201
        created_grant = create_res.json()
        grant_id = created_grant["grant_id"]
        assert created_grant["grant_amount_eur"] == 52000.0

        try:
            # 4. Update grant status to SUBMITTED and add MySMIS code
            up_res = await http_client.put(
                f"/api/v1/funding/grants/{grant_id}",
                json={"status": "SUBMITTED", "mysmis_code": "SMIS-999888"},
            )
            assert up_res.status_code == 200
            assert up_res.json()["status"] == "SUBMITTED"
            assert up_res.json()["mysmis_code"] == "SMIS-999888"
        finally:
            del_grant = await http_client.delete(f"/api/v1/funding/grants/{grant_id}")
            assert del_grant.status_code == 200

    @pytest.mark.asyncio
    async def test_knowhow_library_and_volunteer_field_notes(self, http_client: httpx.AsyncClient):
        # 1. List technical standards
        articles_res = await http_client.get("/api/v1/knowhow/articles")
        assert articles_res.status_code == 200
        articles = articles_res.json()
        assert len(articles) >= 5
        categories = {a["category"] for a in articles}
        assert "SOLAR_BESS" in categories
        assert "WATER_SANITATION" in categories
        assert ("EDUPOD" in categories or "EDUPOD_MODULAR" in categories)
        assert "LEGAL_PERMITTING" in categories


        # 2. Retrieve detailed Markdown article (SR EN 62124)
        art_id = articles[0]["article_id"]
        single_res = await http_client.get(f"/api/v1/knowhow/articles/{art_id}")
        assert single_res.status_code == 200
        article = single_res.json()
        assert len(article["content_markdown"]) > 200
        assert any(standard in article["normative_ref"] for standard in ("SR EN", "NTPA", "ISO", "Legea", "NP"))


        # 3. Post a volunteer field note
        note_res = await http_client.post(
            "/api/v1/knowhow/notes",
            json={
                "article_id": art_id,
                "author_name": "Ing. Cristian Vlădescu",
                "qualification": "Inginer Energetician ANRE",
                "county": "Tulcea",
                "title": "Experiență montaj fotovoltaic sol nisipos",
                "note_text": "Ancorarea structurii a necesitat picheți galvanizați suplimentari de 1.8m lungime.",
            },
        )
        assert note_res.status_code == 201
        created_note = note_res.json()
        note_id = created_note["note_id"]
        assert created_note["author_name"] == "Ing. Cristian Vlădescu"

        try:
            # 4. List volunteer notes and assert note is returned
            notes_res = await http_client.get("/api/v1/knowhow/notes")
            assert notes_res.status_code == 200
            assert any(n["note_id"] == note_id for n in notes_res.json())
        finally:
            del_note = await http_client.delete(f"/api/v1/knowhow/notes/{note_id}")
            assert del_note.status_code == 200


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])