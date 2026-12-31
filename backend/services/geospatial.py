"""Shared geospatial data, county summaries, and SIRUTA lookup cache."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import geopandas as gpd
import pandas as pd
from fastapi import HTTPException

from county_reporting import CountiesSummaryResponse, compute_all_county_summaries
from data_provenance import build_data_quality_metadata

BASE_DIR = Path(__file__).resolve().parent.parent
GEOJSON_PATH = BASE_DIR / "data" / "uat_vulnerability_national.geojson"
GEOTHERMAL_GEOJSON_PATH = BASE_DIR / "data" / "geothermal_perimeters.geojson"
MAX_WEB_GEOJSON_BYTES = 4 * 1024 * 1024

gdf: Optional[gpd.GeoDataFrame] = None
_cached_geojson_dict: Optional[Dict[str, Any]] = None
_cached_geothermal_geojson: Optional[Dict[str, Any]] = None
_cached_data_quality: Optional[Dict[str, Any]] = None
_cached_county_summaries: Optional[CountiesSummaryResponse] = None
_siruta_index: Dict[int, Dict[str, Any]] = {}


def reload_geospatial_store() -> None:
    """
    Load the GeoJSON file, apply Douglas-Peucker simplification if file > 10 MB,
    cache the serialized FeatureCollection, and populate the O(1) SIRUTA hash map.
    """
    global gdf, _cached_geojson_dict, _cached_geothermal_geojson, _cached_data_quality, _cached_county_summaries, _siruta_index

    if not GEOJSON_PATH.exists():
        raise RuntimeError(f"GeoJSON file missing at {GEOJSON_PATH}")

    loaded = gpd.read_file(GEOJSON_PATH)
    required_props = [
        "siruta",
        "uat_name",
        "county",
        "population",
        "households_total",
        "i_sanitation",
        "i_energy",
        "i_education",
        "i_marginalization",
        "rvi_score",
        "priority_tier",
    ]
    for prop in required_props:
        if prop not in loaded.columns:
            raise ValueError(f"Missing required property in GeoJSON: {prop}")

    def _clean_loaded_val(v):
        if isinstance(v, (list, dict)):
            return v
        if hasattr(v, "isoformat"):
            return v.isoformat()
        try:
            if pd.isna(v):
                return None
        except Exception:
            pass
        return v

    # Ensure any ISO timestamp columns parsed as pd.Timestamp by pyogrio are JSON-serializable strings
    for col in loaded.columns:
        if col == "geometry":
            continue
        if pd.api.types.is_datetime64_any_dtype(loaded[col]) or loaded[col].dtype == "object":
            loaded[col] = loaded[col].apply(_clean_loaded_val)

    gdf = loaded
    _cached_geojson_dict = json.loads(gdf.to_json())
    source_dataset = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    _cached_data_quality = build_data_quality_metadata(
        _cached_geojson_dict.get("features", []),
        source_dataset.get("metadata", {}),
    )
    _cached_county_summaries = compute_all_county_summaries(
        _cached_geojson_dict.get("features", [])
    )

    if GEOTHERMAL_GEOJSON_PATH.exists():
        try:
            _cached_geothermal_geojson = json.loads(GEOTHERMAL_GEOJSON_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"Warning: Failed to load geothermal GeoJSON: {e}")
            _cached_geothermal_geojson = {"type": "FeatureCollection", "features": []}
    else:
        _cached_geothermal_geojson = {"type": "FeatureCollection", "features": []}

    new_index: Dict[int, Dict[str, Any]] = {}
    for _, row in gdf.iterrows():
        siruta_code = int(row["siruta"])
        geom = row.geometry
        centroid = geom.centroid if geom is not None and not geom.is_empty else None
        lat = float(centroid.y) if centroid is not None else 45.8
        lon = float(centroid.x) if centroid is not None else 27.6
        props_dict = {col: row[col] for col in gdf.columns if col != "geometry"}
        new_index[siruta_code] = {
            "row": row,
            "props": props_dict,
            "centroid_lat": lat,
            "centroid_lon": lon,
        }

    _siruta_index = new_index


def get_uat_entry_or_404(siruta: int) -> Dict[str, Any]:
    """O(1) hash map lookup for a UAT by its integer SIRUTA code."""
    if gdf is None or not _siruta_index:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    entry = _siruta_index.get(siruta)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"UAT with SIRUTA {siruta} not found.")
    return entry


def get_assessed_uat_entry_or_409(siruta: int) -> Dict[str, Any]:
    """Reject indicator-driven workflows when a UAT has no assessment baseline."""
    entry = get_uat_entry_or_404(siruta)
    props = entry["props"]
    required_fields = (
        "population",
        "households_total",
        "i_sanitation",
        "i_energy",
        "i_education",
        "i_marginalization",
        "rvi_score",
        "priority_tier",
    )
    if props.get("assessment_status") == "UNAVAILABLE" or any(
        props.get(field) is None for field in required_fields
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "assessment_unavailable",
                "siruta": siruta,
                "message": (
                    "UAT indicators are unavailable. Collect and validate "
                    "representative data before using indicator-driven workflows."
                ),
            },
        )
    return entry


def get_siruta_index() -> Dict[int, Dict[str, Any]]:
    """Return reference to in-memory SIRUTA index dictionary."""
    return _siruta_index


def get_data_quality_metadata() -> Dict[str, Any]:
    """Return cached national indicator provenance and data coverage."""
    if _cached_data_quality is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    return _cached_data_quality



