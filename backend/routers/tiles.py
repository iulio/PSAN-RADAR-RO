"""HTTP delivery for pre-generated XYZ MVT and exact UAT properties."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from anyio import to_thread
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from services.geospatial import get_uat_entry_or_404
from services.tiles import (
    MANIFEST_FILENAME,
    TILE_MEDIA_TYPE,
    TileManifest,
    get_tile_path,
    load_tile_manifest,
)

TILES_DIR = Path(
    os.environ.get("PSAN_TILES_DIR", Path(__file__).resolve().parent.parent / "data" / "tiles")
)
TILE_CACHE_CONTROL = "public, max-age=86400, stale-while-revalidate=604800"
METADATA_CACHE_CONTROL = "public, max-age=300, must-revalidate"

router = APIRouter(prefix="/api/v1", tags=["Vector tiles"])


class UatPropertiesResponse(BaseModel):
    """Geometry-free GeoJSON feature; unlike MVT, JSON retains explicit nulls."""

    type: Literal["Feature"] = "Feature"
    id: int
    geometry: None = None
    properties: dict[str, Any]


def _not_found(detail: str = "Tile not found") -> HTTPException:
    return HTTPException(status_code=404, detail=detail)


async def _manifest() -> TileManifest:
    try:
        return await to_thread.run_sync(load_tile_manifest, TILES_DIR)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Vector tiles are not built; run backend/scripts/build_tiles.py ({MANIFEST_FILENAME})",
        ) from exc


def _urls(request: Request) -> tuple[str, str]:
    base = str(request.base_url).rstrip("/")
    return (
        f"{base}/api/v1/tiles/{{z}}/{{x}}/{{y}}.pbf",
        f"{base}/api/v1/tiles/properties/{{siruta}}",
    )


@router.get("/tiles.json")
@router.get("/radar/tiles.json", include_in_schema=False)
async def get_tilejson(request: Request) -> dict[str, Any]:
    """Expose canonical tile URLs, source layers, fields, bounds, and zooms."""
    manifest = await _manifest()
    tile_url, properties_url = _urls(request)
    return manifest.public_tilejson(tile_url, properties_url)


@router.get("/tiles/properties/{siruta}", response_model=UatPropertiesResponse)
async def get_tile_properties(siruta: int) -> UatPropertiesResponse:
    """Read original properties without turning UNAVAILABLE indicators into 0/409."""
    entry = await to_thread.run_sync(get_uat_entry_or_404, siruta)
    return UatPropertiesResponse(id=siruta, properties=dict(entry["props"]))


def _etag(stat: os.stat_result) -> str:
    return f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'


def _cache_headers(etag: str) -> dict[str, str]:
    return {
        "Cache-Control": TILE_CACHE_CONTROL,
        "ETag": etag,
        "Vary": "Accept-Encoding",
        "X-Content-Type-Options": "nosniff",
    }


@router.get("/tiles/{z}/{x}/{y}.pbf")
@router.get("/radar/tiles/{z}/{x}/{y}.pbf", include_in_schema=False)
async def get_tile(request: Request, z: int, x: int, y: int) -> Response:
    """Serve one immutable-path protobuf tile, with conditional HTTP caching."""
    manifest = await _manifest()
    if z < manifest.minzoom or z > manifest.maxzoom or x < 0 or y < 0:
        raise _not_found()
    # Reject malformed world coordinates before consulting generated bounds.
    if x >= (1 << z) or y >= (1 << z):
        raise _not_found()
    tile_range = manifest.tile_ranges.get(str(z))
    if tile_range is None or not tile_range.contains(x, y):
        raise _not_found("Tile is outside the Romanian dataset bounds")

    path = get_tile_path(TILES_DIR, z, x, y)
    try:
        stat = await to_thread.run_sync(path.stat)
    except FileNotFoundError as exc:
        raise _not_found() from exc
    etag = _etag(stat)
    headers = _cache_headers(etag)
    if request.headers.get("if-none-match"):
        candidates = {value.strip() for value in request.headers["if-none-match"].split(",")}
        if "*" in candidates or etag in candidates:
            return Response(status_code=304, headers=headers)
    return FileResponse(
        path,
        media_type=TILE_MEDIA_TYPE,
        headers=headers,
        stat_result=stat,
    )
