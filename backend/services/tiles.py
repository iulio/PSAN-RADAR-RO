"""Shared metadata and validation for the pre-generated Mapbox Vector Tiles."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TILESET_NAME = "PSAN Radar Romania"
UAT_SOURCE_LAYER = "uat"
GEOTHERMAL_SOURCE_LAYER = "geothermal"
TILE_EXTENT = 256
MIN_ZOOM = 0
MAX_ZOOM = 10
TILE_MEDIA_TYPE = "application/vnd.mapbox-vector-tile"
MANIFEST_FILENAME = "tilejson.json"

# Keep the four public P3 fields plus the attributes used by the existing map
# filters and popup. Full source properties remain available per SIRUTA.
UAT_TILE_FIELDS: dict[str, str] = {
    "siruta": "Number",
    "rvi_score": "Number",
    "priority_tier": "String",
    "assessment_status": "String",
    "uat_name": "String",
    "county": "String",
    "i_energy": "Number",
    "i_sanitation": "Number",
    "i_education": "Number",
    "has_geothermal": "Boolean",
}
GEOTHERMAL_TILE_FIELDS: dict[str, str] = {
    "perimeter_name": "String",
    "stage": "String",
    "substance": "String",
    "operator": "String",
    "county_name": "String",
    "locality": "String",
}


class VectorLayerDefinition(BaseModel):
    """TileJSON vector-layer metadata."""

    id: str
    fields: dict[str, str]
    minzoom: int = MIN_ZOOM
    maxzoom: int = MAX_ZOOM


class TileRange(BaseModel):
    """Inclusive XYZ range generated for one zoom level."""

    min_x: int = Field(ge=0)
    max_x: int = Field(ge=0)
    min_y: int = Field(ge=0)
    max_y: int = Field(ge=0)

    def contains(self, x: int, y: int) -> bool:
        return self.min_x <= x <= self.max_x and self.min_y <= y <= self.max_y


class TileManifest(BaseModel):
    """On-disk TileJSON document plus private generation/lookup metadata."""

    model_config = ConfigDict(extra="allow")

    tilejson: str = "3.0.0"
    name: str = TILESET_NAME
    scheme: Literal["xyz"] = "xyz"
    tiles: list[str] = Field(default_factory=list)
    minzoom: int = MIN_ZOOM
    maxzoom: int = MAX_ZOOM
    bounds: tuple[float, float, float, float]
    center: tuple[float, float, float]
    vector_layers: list[VectorLayerDefinition]
    tile_size: int = TILE_EXTENT
    tile_ranges: dict[str, TileRange]
    source_sha256: str
    geothermal_sha256: str | None = None
    uat_count: int = Field(ge=0)

    def public_tilejson(self, tile_url: str, properties_url: str) -> dict:
        """Return public TileJSON with request-specific absolute URLs."""
        document = self.model_dump(
            exclude={"tile_ranges", "source_sha256", "geothermal_sha256"}
        )
        document["tiles"] = [tile_url]
        document["properties_url"] = properties_url
        return document


@lru_cache(maxsize=16)
def _load_manifest_cached(path: str, modified_ns: int) -> TileManifest:
    # modified_ns is part of the key so an atomic tile rebuild refreshes cache.
    del modified_ns
    return TileManifest.model_validate_json(Path(path).read_text(encoding="utf-8"))


def load_tile_manifest(directory: Path) -> TileManifest:
    """Load and validate a manifest, caching only its current file version."""
    path = directory / MANIFEST_FILENAME
    return _load_manifest_cached(str(path.resolve()), path.stat().st_mtime_ns)


def get_tile_path(directory: Path, z: int, x: int, y: int) -> Path:
    """Build a traversal-safe path from already validated integer coordinates."""
    return directory / str(z) / str(x) / f"{y}.pbf"
