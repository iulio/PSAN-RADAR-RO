"""Focused tests for reproducible MVT generation and its HTTP contract."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import mapbox_vector_tile
import mercantile
import pytest
from fastapi import FastAPI

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import routers.tiles as tiles_module
from scripts.build_tiles import build_tiles
from services.tiles import TILE_EXTENT, TILE_MEDIA_TYPE


def _feature(siruta: int, west: int, rvi: float | None, status: str) -> dict:
    return {
        "type": "Feature",
        "properties": {
            "siruta": siruta,
            "uat_name": f"UAT {siruta}",
            "county": "Test",
            "rvi_score": rvi,
            "priority_tier": "HIGH" if rvi is not None else None,
            "assessment_status": status,
            "i_energy": 0.7 if rvi is not None else None,
            "i_sanitation": 0.6 if rvi is not None else None,
            "i_education": 0.4 if rvi is not None else None,
            "has_geothermal": rvi is not None,
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [west, 44], [west + 1, 44], [west + 1, 45],
                [west, 45], [west, 44],
            ]],
        },
    }


@pytest.fixture(scope="module")
def tile_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("mvt")
    source = root / "uat.geojson"
    geothermal = root / "geothermal.geojson"
    source.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [
            _feature(101, 21, 62.5, "ESTIMATED"),
            _feature(202, 24, None, "UNAVAILABLE"),
        ],
    }), encoding="utf-8")
    geothermal.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {
                "perimeter_name": "Test perimeter",
                "stage": "EXPLOATARE",
                "substance": "Ape geotermale",
                "operator": "Test operator",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[21.2, 44.2], [21.8, 44.2], [21.8, 44.8],
                                 [21.2, 44.8], [21.2, 44.2]]],
            },
        }],
    }), encoding="utf-8")
    output = root / "tiles"
    stats = build_tiles(source, geothermal, output, min_zoom=0, max_zoom=6)
    assert stats["tile_count"] > 0
    assert stats["max_tile_bytes"] < 4 * 1024 * 1024
    return output


@pytest.fixture
async def client(tile_dir: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tiles_module, "TILES_DIR", tile_dir)
    app = FastAPI()
    app.include_router(tiles_module.router)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as value:
        yield value


def _decoded_uat(content: bytes, siruta: int) -> dict:
    decoded = mapbox_vector_tile.decode(content)
    assert decoded["uat"]["extent"] == TILE_EXTENT
    assert decoded["geothermal"]["extent"] == TILE_EXTENT
    return next(
        feature for feature in decoded["uat"]["features"]
        if feature["properties"]["siruta"] == siruta
    )


@pytest.mark.asyncio
async def test_tilejson_exposes_url_layers_and_fields(client: httpx.AsyncClient):
    response = await client.get("/api/v1/tiles.json")
    assert response.status_code == 200
    document = response.json()
    assert document["tiles"] == ["http://test/api/v1/tiles/{z}/{x}/{y}.pbf"]
    assert document["minzoom"] == 0
    assert document["maxzoom"] == 6
    layers = {layer["id"]: layer for layer in document["vector_layers"]}
    assert layers["uat"]["fields"]["siruta"] == "Number"
    assert layers["uat"]["fields"]["rvi_score"] == "Number"
    assert layers["uat"]["fields"]["priority_tier"] == "String"
    assert layers["uat"]["fields"]["assessment_status"] == "String"
    assert "geothermal" in layers


@pytest.mark.asyncio
async def test_tile_endpoint_content_type_cache_and_alias(client: httpx.AsyncClient):
    tile = mercantile.tile(21.5, 44.5, 6)
    url = f"/api/v1/tiles/{tile.z}/{tile.x}/{tile.y}.pbf"
    response = await client.get(url)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(TILE_MEDIA_TYPE)
    assert "max-age=86400" in response.headers["cache-control"]
    assert len(response.content) < 4 * 1024 * 1024
    feature = _decoded_uat(response.content, 101)
    assert feature["properties"]["rvi_score"] == 62.5
    assert feature["properties"]["assessment_status"] == "ESTIMATED"
    assert feature["id"] == 101

    cached = await client.get(url, headers={"If-None-Match": response.headers["etag"]})
    assert cached.status_code == 304
    assert not cached.content
    alias = await client.get(f"/api/v1/radar/tiles/{tile.z}/{tile.x}/{tile.y}.pbf")
    assert alias.status_code == 200


@pytest.mark.asyncio
async def test_unavailable_uat_keeps_null_rvi_semantics(client: httpx.AsyncClient):
    tile = mercantile.tile(24.5, 44.5, 6)
    response = await client.get(f"/api/v1/tiles/{tile.z}/{tile.x}/{tile.y}.pbf")
    assert response.status_code == 200
    properties = _decoded_uat(response.content, 202)["properties"]
    # MVT v2 omits null tags; MapLibre evaluates their get expressions as null.
    assert properties.get("rvi_score") is None
    assert properties.get("priority_tier") is None
    assert properties["assessment_status"] == "UNAVAILABLE"
    assert properties["siruta"] == 202


@pytest.mark.asyncio
async def test_tile_outside_bounds_and_bad_world_coordinates_return_404(
    client: httpx.AsyncClient,
):
    outside = await client.get("/api/v1/tiles/6/0/0.pbf")
    assert outside.status_code == 404
    invalid = await client.get("/api/v1/tiles/6/64/0.pbf")
    assert invalid.status_code == 404
    unsupported_zoom = await client.get("/api/v1/tiles/11/0/0.pbf")
    assert unsupported_zoom.status_code == 404


@pytest.mark.asyncio
async def test_properties_api_preserves_explicit_nulls_without_409(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        tiles_module,
        "get_uat_entry_or_404",
        lambda siruta: {
            "props": {
                "siruta": siruta,
                "rvi_score": None,
                "priority_tier": None,
                "assessment_status": "UNAVAILABLE",
            }
        },
    )
    response = await client.get("/api/v1/tiles/properties/202")
    assert response.status_code == 200
    assert response.json() == {
        "type": "Feature",
        "id": 202,
        "geometry": None,
        "properties": {
            "siruta": 202,
            "rvi_score": None,
            "priority_tier": None,
            "assessment_status": "UNAVAILABLE",
        },
    }
