#!/usr/bin/env python3
"""
PSAN Radar — Ingest Geothermal Concession Perimeters from data.gov.ro (ANRM)
===========================================================================

Downloads active mining exploitation and exploration licenses from data.gov.ro,
extracts geothermal water ("Ape geotermale") concession perimeters, reprojects
from Stereo 70 (EPSG:3844) to WGS84 (EPSG:4326), performs spatial intersection
with Romanian UATs, exports `data/geothermal_perimeters.geojson`, and enriches
`data/uat_vulnerability_national.geojson` with geothermal indicators.
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.validation import make_valid

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# =============================================================================
# CONFIGURATION
# =============================================================================

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
UAT_GEOJSON_PATH = DATA_DIR / "uat_vulnerability_national.geojson"
OUTPUT_GEOTHERMAL_PATH = DATA_DIR / "geothermal_perimeters.geojson"

SOURCES = [
    {
        "stage": "EXPLOATARE",
        "title": "Licențe Exploatare Active",
        "url": (
            "https://data.gov.ro/dataset/a20068e3-faa9-4fa9-8b89-eecf743bbf11/"
            "resource/8a41949f-6d17-4564-9524-8bb2f11cd1d3/download/"
            "licente-exploatare-active.zip"
        ),
    },
    {
        "stage": "EXPLORARE",
        "title": "Licențe Explorare Active",
        "url": (
            "https://data.gov.ro/dataset/b3cb138f-abc7-431f-aee4-ec88929c076b/"
            "resource/43b5080d-03b5-447e-a2cd-19a1f87adac6/download/"
            "licente-explorare-active.zip"
        ),
    },
]

DOWNLOAD_TIMEOUT = 45
SIMPLIFY_TOLERANCE = 0.0005  # degrees (~50 m)


def fetch_geothermal_perimeters() -> gpd.GeoDataFrame:
    """Fetch, extract, filter, and normalize geothermal shapefiles from data.gov.ro."""
    all_frames: list[gpd.GeoDataFrame] = []

    for source in SOURCES:
        stage = source["stage"]
        url = source["url"]
        print(f"Downloading {source['title']} from {url}...")
        response = requests.get(url, timeout=DOWNLOAD_TIMEOUT)
        response.raise_for_status()

        with tempfile.TemporaryDirectory() as tmpdir:
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                archive.extractall(tmpdir)

            shp_files = [
                os.path.join(tmpdir, f)
                for f in os.listdir(tmpdir)
                if f.lower().endswith(".shp")
            ]
            if not shp_files:
                raise ValueError(f"No shapefile found in {source['title']} archive")

            gdf = gpd.read_file(shp_files[0])
            print(f"Loaded {len(gdf)} total mining licenses for stage {stage}.")

            # Filter for geothermal water
            subst_col = "SUBSTANTE" if "SUBSTANTE" in gdf.columns else "substanta"
            mask = gdf[subst_col].astype(str).str.contains("geoterm", case=False, na=False)
            geo_gdf = gdf[mask].copy()
            print(f"  Found {len(geo_gdf)} geothermal perimeters in {stage}.")

            # Standardize attributes
            geo_gdf["stage"] = stage
            geo_gdf["perimeter_name"] = geo_gdf.get("NUME_PERIM", "").astype(str).str.strip()
            geo_gdf["operator"] = geo_gdf.get("AGENT_ECON", "").astype(str).str.strip()
            geo_gdf["substance"] = geo_gdf.get(subst_col, "").astype(str).str.strip()
            geo_gdf["county_name"] = geo_gdf.get("JUDETE", "").astype(str).str.strip()
            geo_gdf["locality"] = geo_gdf.get("LOCALIZARE", "").astype(str).str.strip()

            all_frames.append(geo_gdf)

    combined = gpd.GeoDataFrame(pd.concat(all_frames, ignore_index=True), crs=all_frames[0].crs)
    print(f"Total geothermal licenses combined: {len(combined)}")

    # Ensure valid geometries
    combined["geometry"] = combined["geometry"].apply(
        lambda g: make_valid(g) if g is not None and not g.is_valid else g
    )

    # Reproject from Stereo 70 (EPSG:3844) to WGS84 (EPSG:4326)
    if combined.crs is not None and combined.crs.to_epsg() != 4326:
        combined = combined.to_crs(epsg=4326)

    # Apply light simplification while preserving topology
    combined["geometry"] = combined["geometry"].simplify(
        SIMPLIFY_TOLERANCE, preserve_topology=True
    )
    combined = combined[combined["geometry"].is_valid & ~combined["geometry"].is_empty].copy()

    # Retain clean properties for web GIS
    columns_to_keep = [
        "perimeter_name",
        "stage",
        "operator",
        "substance",
        "county_name",
        "locality",
        "geometry",
    ]
    return combined[columns_to_keep]


def enrich_uats_with_geothermal(
    geothermal_gdf: gpd.GeoDataFrame,
) -> tuple[dict, int]:
    """Spatially intersect geothermal licenses with UATs and update GeoJSON."""
    if not UAT_GEOJSON_PATH.exists():
        raise FileNotFoundError(f"UAT GeoJSON missing at {UAT_GEOJSON_PATH}")

    with UAT_GEOJSON_PATH.open("r", encoding="utf-8") as f:
        uat_data = json.load(f)

    uats_gdf = gpd.GeoDataFrame.from_features(uat_data["features"], crs="EPSG:4326")
    joined = gpd.sjoin(geothermal_gdf, uats_gdf, how="inner", predicate="intersects")
    print(f"Spatial join completed: {len(joined)} intersections found.")

    # Group geothermal metadata by SIRUTA
    uat_geo_info: dict[int, dict] = defaultdict(
        lambda: {"count": 0, "operators": set(), "perimeters": []}
    )

    for _, row in joined.iterrows():
        try:
            siruta = int(row["siruta"])
        except (ValueError, TypeError):
            continue
        info = uat_geo_info[siruta]
        info["count"] += 1
        operator = str(row["operator"]).strip()
        if operator and operator != "nan":
            info["operators"].add(operator)
        perim = str(row["perimeter_name"]).strip()
        if perim and perim != "nan" and perim not in info["perimeters"]:
            info["perimeters"].append(perim)

    enriched_count = 0
    for feature in uat_data["features"]:
        props = feature["properties"]
        siruta = int(props["siruta"])
        if siruta in uat_geo_info:
            info = uat_geo_info[siruta]
            props["has_geothermal"] = True
            props["geothermal_licenses_count"] = info["count"]
            props["geothermal_operators"] = sorted(list(info["operators"]))
            props["geothermal_perimeters"] = info["perimeters"][:10]  # Cap list
            enriched_count += 1
        else:
            props["has_geothermal"] = False
            props["geothermal_licenses_count"] = 0
            props["geothermal_operators"] = []
            props["geothermal_perimeters"] = []

    print(f"Enriched {enriched_count} UATs with active geothermal concessions.")
    return uat_data, enriched_count


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Fetch and process geothermal perimeters
    geo_gdf = fetch_geothermal_perimeters()

    # 2. Export geothermal vector layer
    geo_geojson = json.loads(geo_gdf.to_json())
    geo_geojson["name"] = "anrm_geothermal_concessions"
    geo_geojson["metadata"] = {
        "source": "ANRM via data.gov.ro (Licente active exploatare si explorare)",
        "substance": "Ape geotermale (Legea minelor 85/2003)",
        "crs": "EPSG:4326 (WGS84)",
        "perimeter_count": len(geo_gdf),
    }

    OUTPUT_GEOTHERMAL_PATH.write_text(
        json.dumps(geo_geojson, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    size_kb = OUTPUT_GEOTHERMAL_PATH.stat().st_size / 1024
    print(f"Exported {len(geo_gdf)} geothermal perimeters to {OUTPUT_GEOTHERMAL_PATH} ({size_kb:.1f} KB).")

    # 3. Enrich national UAT dataset
    updated_uat_geojson, enriched_count = enrich_uats_with_geothermal(geo_gdf)
    updated_uat_geojson["metadata"]["geothermal_source"] = "ANRM via data.gov.ro"
    updated_uat_geojson["metadata"]["geothermal_uat_count"] = enriched_count

    # Write atomically
    temp_path = UAT_GEOJSON_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(updated_uat_geojson, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temp_path.replace(UAT_GEOJSON_PATH)
    print(f"Updated national UAT dataset: {UAT_GEOJSON_PATH}")

    # Also update backup
    bak_path = UAT_GEOJSON_PATH.with_suffix(".geojson.bak")
    bak_path.write_text(
        json.dumps(updated_uat_geojson, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Updated backup at {bak_path}")


if __name__ == "__main__":
    main()
