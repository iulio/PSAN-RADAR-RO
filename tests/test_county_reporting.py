"""
Backend tests for County Reporting & Comparative GIS Export Suite
"""

import sys
from pathlib import Path
import pytest
import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app


@pytest.fixture(scope="function")
async def http_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30.0) as client:
        yield client


@pytest.mark.asyncio
async def test_get_all_counties_summary(http_client: httpx.AsyncClient):
    response = await http_client.get("/api/v1/radar/counties/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["total_counties"] == 42
    assert data["total_national_uats"] == 3181
    assert data["total_assessed_uats"] == 741
    assert data["national_coverage_pct"] == 23.3
    assert len(data["counties"]) == 42

    vaslui = next((c for c in data["counties"] if c["county"] == "Vaslui"), None)
    assert vaslui is not None
    assert vaslui["total_uats"] == 86
    assert 0 < vaslui["assessed_uats"] <= 86
    assert vaslui["coverage_pct"] == round(vaslui["assessed_uats"] / 86 * 100, 1)
    if vaslui["top_vulnerable_uats"]:
        assert vaslui["avg_rvi_score"] is not None
        assert len(vaslui["top_vulnerable_uats"]) <= 5
        assert vaslui["top_vulnerable_uats"][0]["rvi_score"] >= vaslui["top_vulnerable_uats"][-1]["rvi_score"]


@pytest.mark.asyncio
async def test_get_single_county_summary(http_client: httpx.AsyncClient):
    response = await http_client.get("/api/v1/radar/county/Vaslui/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["county"] == "Vaslui"
    assert data["total_uats"] == 86

    # Case-insensitive
    response_lower = await http_client.get("/api/v1/radar/county/vaslui/summary")
    assert response_lower.status_code == 200
    assert response_lower.json()["county"] == "Vaslui"

    # Non-existent county
    response_404 = await http_client.get("/api/v1/radar/county/Atlantis/summary")
    assert response_404.status_code == 404


@pytest.mark.asyncio
async def test_county_brief_pdf_export(http_client: httpx.AsyncClient):
    response = await http_client.get("/api/v1/radar/county/Vaslui/export-pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "fisa_judeteana_vaslui.pdf" in response.headers["content-disposition"]
    content = response.content
    assert content.startswith(b"%PDF-")
    assert len(content) > 1000


@pytest.mark.asyncio
async def test_unassessed_county_summary_and_pdf(http_client: httpx.AsyncClient):
    # Alba has official population coverage but no validated indicator baseline.
    response = await http_client.get("/api/v1/radar/county/Alba/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["county"] == "Alba"
    assert data["total_uats"] == 78
    assert data["assessed_uats"] == 0
    assert data["coverage_pct"] == 0.0
    assert data["avg_rvi_score"] is None
    assert len(data["top_vulnerable_uats"]) <= 5

    # Ensure PDF export handles county report gracefully without crash
    pdf_resp = await http_client.get("/api/v1/radar/county/Alba/export-pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")


def test_unassessed_county_summary_graceful_handling():
    from county_reporting import compute_county_summary
    synthetic_unassessed = [
        {
            "properties": {
                "county": "TestJudet",
                "uat_name": f"Comuna {i}",
                "siruta": 99000 + i,
                "assessment_status": "UNAVAILABLE",
                "rvi_score": None,
                "priority_tier": None,
            }
        }
        for i in range(5)
    ]
    summary = compute_county_summary("TestJudet", synthetic_unassessed)
    assert summary.total_uats == 5
    assert summary.assessed_uats == 0
    assert summary.coverage_pct == 0.0
    assert summary.avg_rvi_score is None
    assert len(summary.top_vulnerable_uats) == 0


@pytest.mark.asyncio
async def test_county_geojson_export(http_client: httpx.AsyncClient):
    response = await http_client.get("/api/v1/radar/county/Vaslui/export-geojson")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/geo+json"
    assert "uat_vaslui.geojson" in response.headers["content-disposition"]
    data = response.json()
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 86
    assert all(f["properties"]["county"] == "Vaslui" for f in data["features"])


@pytest.mark.asyncio
async def test_national_and_filtered_csv_export(http_client: httpx.AsyncClient):
    # National export
    res_nat = await http_client.get("/api/v1/radar/export/csv")
    assert res_nat.status_code == 200
    assert "text/csv" in res_nat.headers["content-type"]
    text = res_nat.content.decode("utf-8")
    assert text.startswith("\ufeff")  # UTF-8 BOM
    lines = text.strip().split("\r\n") if "\r\n" in text else text.strip().split("\n")
    assert len(lines) == 3182  # Header + 3,181 UATs
    assert "Cod SIRUTA;Nume UAT;Județ" in lines[0]

    # Filtered export: county=Vaslui and tier=CRITICAL
    res_filtered = await http_client.get("/api/v1/radar/export/csv?county=Vaslui&priority_tier=CRITICAL")
    assert res_filtered.status_code == 200
    filtered_text = res_filtered.content.decode("utf-8")
    filtered_lines = filtered_text.strip().split("\r\n") if "\r\n" in filtered_text else filtered_text.strip().split("\n")
    assert len(filtered_lines) > 1
    # All data lines should have Vaslui and CRITICAL
    for line in filtered_lines[1:]:
        assert "Vaslui" in line
        assert "CRITICAL" in line
