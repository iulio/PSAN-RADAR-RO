"""
Automated integration tests for ANRM Geothermal data ingestion,
perimeters GeoJSON endpoint, filtering, and EU dossier enrichment.
"""

import sys
from pathlib import Path
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402


def test_geothermal_perimeters_endpoint():
    """Verify that the official ANRM geothermal perimeters layer is served correctly."""
    client = TestClient(app)
    response = client.get("/api/v1/radar/geothermal/perimeters")
    assert response.status_code == 200
    data = response.json()
    assert data.get("type") == "FeatureCollection"
    features = data.get("features", [])
    assert len(features) == 147
    first = features[0]
    assert "geometry" in first
    assert "properties" in first
    props = first["properties"]
    assert "perimeter_name" in props
    assert "substance" in props
    assert "operator" in props
    assert "stage" in props
    assert "geoterm" in props["substance"].lower()


def test_geothermal_filter_endpoint():
    """Verify filtering UATs by geothermal concession presence."""
    client = TestClient(app)
    response = client.get("/api/v1/radar/filter?has_geothermal=true")
    assert response.status_code == 200
    data = response.json()
    assert data.get("type") == "FeatureCollection"
    features = data.get("features", [])
    assert len(features) == 62
    for feat in features:
        props = feat["properties"]
        assert props.get("has_geothermal") is True
        assert props.get("geothermal_licenses_count") > 0
        assert len(props.get("geothermal_perimeters", [])) > 0


def test_geothermal_uat_dossier_requires_measured_indicators():
    """Official concession overlays must not be presented as vulnerability measurements."""
    client = TestClient(app)
    response = client.get("/api/v1/radar/uat/9262/dossier")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "assessment_unavailable"

    filtered = client.get("/api/v1/radar/filter?has_geothermal=true").json()
    arad = next(feature for feature in filtered["features"] if feature["properties"]["siruta"] == 9262)
    assert arad["properties"]["has_geothermal"] is True
    assert arad["properties"]["geothermal_licenses_count"] >= 1
    assert arad["properties"]["geothermal_perimeters"]
    assert arad["properties"]["rvi_score"] is None
