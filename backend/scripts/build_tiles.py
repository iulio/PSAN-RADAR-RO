#!/usr/bin/env python3
"""Build deterministic z0-z10 XYZ Mapbox Vector Tiles for the PSAN map.

Run from the repository root with the backend virtual environment:
    python backend/scripts/build_tiles.py

The source GeoJSON files are read-only. Output is staged beside the destination
and swapped into place only after every tile and the manifest succeed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import geopandas as gpd
import mapbox_vector_tile
import mercantile
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree
from shapely.validation import make_valid
from mapbox_vector_tile.encoder import on_invalid_geometry_make_valid

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.tiles import (  # noqa: E402
    GEOTHERMAL_SOURCE_LAYER,
    GEOTHERMAL_TILE_FIELDS,
    MANIFEST_FILENAME,
    MAX_ZOOM,
    MIN_ZOOM,
    TILE_EXTENT,
    TILESET_NAME,
    UAT_SOURCE_LAYER,
    UAT_TILE_FIELDS,
    TileManifest,
    TileRange,
)

DEFAULT_SOURCE = BACKEND_DIR / "data" / "uat_vulnerability_national.geojson"
DEFAULT_GEOTHERMAL = BACKEND_DIR / "data" / "geothermal_perimeters.geojson"
DEFAULT_OUTPUT = BACKEND_DIR / "data" / "tiles"
MAX_TILE_BYTES = 4 * 1024 * 1024


@dataclass
class _Layer:
    name: str
    fields: dict[str, str]
    geometries: list[BaseGeometry]
    properties: list[dict[str, Any]]
    tree: STRtree
    id_property: str | None = None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _polygonal(geometry: BaseGeometry | None) -> BaseGeometry | None:
    """Discard zero-area intersection artefacts unsupported by polygon layers."""
    if geometry is None or geometry.is_empty:
        return None
    if isinstance(geometry, Polygon):
        return geometry if geometry.area > 0 else None
    if isinstance(geometry, MultiPolygon):
        parts = [part for part in geometry.geoms if part.area > 0]
        if not parts:
            return None
        return geometry if len(parts) == len(geometry.geoms) else MultiPolygon(parts)
    if geometry.geom_type == "GeometryCollection":
        parts: list[Polygon] = []
        for child in geometry.geoms:
            cleaned = _polygonal(child)
            if isinstance(cleaned, Polygon):
                parts.append(cleaned)
            elif isinstance(cleaned, MultiPolygon):
                parts.extend(cleaned.geoms)
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else MultiPolygon(parts)
    return None


def _property_value(value: Any) -> str | int | float | bool | None:
    """Convert pandas/numpy scalars to MVT scalars without inventing nulls."""
    if value is None:
        return None
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return str(value)


def _load_layer(
    path: Path,
    name: str,
    fields: dict[str, str],
    id_property: str | None = None,
) -> tuple[_Layer, tuple[float, float, float, float]]:
    frame = gpd.read_file(path)
    if frame.empty:
        raise ValueError(f"{name} source contains no features: {path}")
    if frame.crs is None:
        raise ValueError(f"{name} source has no CRS: {path}")
    if id_property:
        required = {"siruta", "rvi_score", "priority_tier", "assessment_status"}
        missing = sorted(required.difference(frame.columns))
        if missing:
            raise ValueError(f"Missing required UAT properties: {', '.join(missing)}")

    bounds = tuple(float(value) for value in frame.to_crs(4326).total_bounds)
    frame = frame.to_crs(3857)
    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    for field in fields:
        if field not in frame.columns:
            frame[field] = None
    if id_property:
        frame = frame.sort_values(id_property, kind="stable")
    else:
        frame = frame.sort_values(
            ["perimeter_name", "stage", "operator"], kind="stable", na_position="last"
        )

    geometries: list[BaseGeometry] = []
    properties: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        geometry = row.geometry
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        geometry = _polygonal(geometry)
        if geometry is None:
            continue
        raw_properties = row._asdict()
        cleaned = {field: _property_value(raw_properties.get(field)) for field in fields}
        if id_property:
            if cleaned.get(id_property) is None:
                raise ValueError(f"Every UAT must have a non-null {id_property}")
            cleaned[id_property] = int(cleaned[id_property])
        # MVT v2 has no null tag. Omitted keys read as null in MapLibre; the
        # properties endpoint retains the exact JSON null representation.
        cleaned = {key: value for key, value in cleaned.items() if value is not None}
        geometries.append(geometry)
        properties.append(cleaned)

    if not geometries:
        raise ValueError(f"{name} source contains no non-empty polygon geometry")
    return (
        _Layer(
            name=name,
            fields=fields,
            geometries=geometries,
            properties=properties,
            tree=STRtree(geometries),
            id_property=id_property,
        ),
        bounds,  # type: ignore[return-value]
    )


def _layer_features(layer: _Layer, clip: BaseGeometry, tolerance: float) -> Iterable[dict]:
    indices = sorted(int(index) for index in layer.tree.query(clip))
    for index in indices:
        geometry = layer.geometries[index].intersection(clip)
        geometry = _polygonal(geometry)
        if geometry is None:
            continue
        geometry = _polygonal(geometry.simplify(tolerance, preserve_topology=True))
        if geometry is None:
            continue
        feature = {
            "geometry": geometry,
            "properties": layer.properties[index],
        }
        if layer.id_property:
            feature["id"] = layer.properties[index][layer.id_property]
        yield feature


def _encode_tile(layers: list[_Layer], tile: mercantile.Tile, extent: int) -> bytes:
    bounds = mercantile.xy_bounds(tile)
    tile_box = box(bounds.left, bounds.bottom, bounds.right, bounds.top)
    # One unit of overlap avoids cracks along shared XYZ boundaries.
    clip = tile_box.buffer((bounds.right - bounds.left) / extent)
    tolerance = (bounds.right - bounds.left) / extent * 0.25
    payload = [
        {
            "name": layer.name,
            "features": list(_layer_features(layer, clip, tolerance)),
        }
        for layer in layers
    ]
    return mapbox_vector_tile.encode(
        payload,
        default_options={
            "extents": extent,
            "quantize_bounds": (bounds.left, bounds.bottom, bounds.right, bounds.top),
            "on_invalid_geometry": on_invalid_geometry_make_valid,
        },
    )


def build_tiles(
    source_path: Path = DEFAULT_SOURCE,
    geothermal_path: Path = DEFAULT_GEOTHERMAL,
    output_dir: Path = DEFAULT_OUTPUT,
    min_zoom: int = MIN_ZOOM,
    max_zoom: int = MAX_ZOOM,
    extent: int = TILE_EXTENT,
) -> dict[str, Any]:
    """Generate an XYZ directory and return deterministic build statistics."""
    source_path = Path(source_path)
    geothermal_path = Path(geothermal_path)
    output_dir = Path(output_dir)
    if not 0 <= min_zoom <= max_zoom <= MAX_ZOOM:
        raise ValueError(f"Zoom range must be within {MIN_ZOOM}-{MAX_ZOOM}")
    if extent != TILE_EXTENT:
        raise ValueError(f"PSAN tiles use a {TILE_EXTENT}-unit MVT extent")

    source_hash = _sha256(source_path)
    geothermal_hash = _sha256(geothermal_path)
    uat, bounds = _load_layer(source_path, UAT_SOURCE_LAYER, UAT_TILE_FIELDS, "siruta")
    geothermal, _ = _load_layer(
        geothermal_path, GEOTHERMAL_SOURCE_LAYER, GEOTHERMAL_TILE_FIELDS
    )
    layers = [uat, geothermal]
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{output_dir.name}-building-", dir=output_dir.parent)
    )
    ranges: dict[str, TileRange] = {}
    tile_count = 0
    total_bytes = 0
    max_tile_bytes = 0
    max_tile = ""

    try:
        for zoom in range(min_zoom, max_zoom + 1):
            zoom_tiles = list(mercantile.tiles(*bounds, zooms=[zoom]))
            for tile in zoom_tiles:
                encoded = _encode_tile(layers, tile, extent)
                if len(encoded) > MAX_TILE_BYTES:
                    raise ValueError(
                        f"Tile {tile.z}/{tile.x}/{tile.y} is {len(encoded)} bytes; "
                        f"the limit is {MAX_TILE_BYTES}"
                    )
                destination = staging / str(tile.z) / str(tile.x) / f"{tile.y}.pbf"
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(encoded)
                tile_count += 1
                total_bytes += len(encoded)
                if len(encoded) > max_tile_bytes:
                    max_tile_bytes = len(encoded)
                    max_tile = f"{tile.z}/{tile.x}/{tile.y}.pbf"
            ranges[str(zoom)] = TileRange(
                min_x=min(tile.x for tile in zoom_tiles),
                max_x=max(tile.x for tile in zoom_tiles),
                min_y=min(tile.y for tile in zoom_tiles),
                max_y=max(tile.y for tile in zoom_tiles),
            )
            print(f"z{zoom}: {len(zoom_tiles)} tiles", flush=True)

        if source_hash != _sha256(source_path) or geothermal_hash != _sha256(geothermal_path):
            raise RuntimeError("A source GeoJSON changed during tile generation; rerun the build")
        west, south, east, north = bounds
        manifest = TileManifest(
            bounds=bounds,
            center=((west + east) / 2, (south + north) / 2, 5.0),
            minzoom=min_zoom,
            maxzoom=max_zoom,
            tile_size=extent,
            tile_ranges=ranges,
            source_sha256=source_hash,
            geothermal_sha256=geothermal_hash,
            uat_count=len(uat.geometries),
            vector_layers=[
                {
                    "id": layer.name,
                    "fields": layer.fields,
                    "minzoom": min_zoom,
                    "maxzoom": max_zoom,
                }
                for layer in layers
            ],
            tile_count=tile_count,
            total_bytes=total_bytes,
            max_tile_bytes=max_tile_bytes,
            max_tile=max_tile,
        )
        (staging / MANIFEST_FILENAME).write_text(
            manifest.model_dump_json(indent=2), encoding="utf-8"
        )

        backup: Path | None = None
        if output_dir.exists():
            backup = output_dir.with_name(f".{output_dir.name}-backup-{uuid.uuid4().hex}")
            output_dir.replace(backup)
        try:
            staging.replace(output_dir)
        except Exception:
            if backup is not None and backup.exists() and not output_dir.exists():
                backup.replace(output_dir)
            raise
        if backup is not None:
            shutil.rmtree(backup)
    finally:
        if staging.exists():
            shutil.rmtree(staging)

    return {
        "output": str(output_dir),
        "tile_count": tile_count,
        "total_bytes": total_bytes,
        "max_tile_bytes": max_tile_bytes,
        "max_tile": max_tile,
        "bounds": bounds,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--geothermal", type=Path, default=DEFAULT_GEOTHERMAL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--min-zoom", type=int, default=MIN_ZOOM)
    parser.add_argument("--max-zoom", type=int, default=MAX_ZOOM)
    args = parser.parse_args()
    stats = build_tiles(
        source_path=args.source,
        geothermal_path=args.geothermal,
        output_dir=args.output,
        min_zoom=args.min_zoom,
        max_zoom=args.max_zoom,
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
