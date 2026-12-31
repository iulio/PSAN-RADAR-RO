"""Core radar, reporting, export, and grant endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from cache import get_json as cache_get_json, set_json as cache_set_json
from county_reporting import (
    CountiesSummaryResponse,
    CountySummary,
    build_county_brief_pdf,
    compute_county_summary,
    export_uats_to_csv,
)
from grant_narrative_agent import (
    GrantNarrative,
    GrantProjectIdea,
    draft_grant_narrative,
    generate_grant_ideas_for_uat,
    resolve_programme_spec,
)
from pdf_generator import build_uat_dossier_pdf
from services.dossier import EUProjectDossier, generate_dossier_for_uat
from services import geospatial as store
from services.geospatial import (
    GEOTHERMAL_GEOJSON_PATH,
    MAX_WEB_GEOJSON_BYTES,
    get_assessed_uat_entry_or_409,
    get_data_quality_metadata,
)

router = APIRouter()

class HealthResponse(BaseModel):
    status: str = Field(..., description="Status of the API")
    total_records: int = Field(..., description="Total number of UAT records")
    o1_index_size: int = Field(..., description="Number of UATs indexed in O(1) hash map")
    timestamp: str = Field(..., description="ISO timestamp of the response")


@router.get("/api/v1/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Health check endpoint with O(1) index verification."""
    if store.gdf is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    return HealthResponse(
        status="ok",
        total_records=len(store.gdf),
        o1_index_size=len(store._siruta_index),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/api/v1/radar/geojson")
async def get_geojson(
    county: Optional[str] = Query(None, description="County chunk to retrieve"),
) -> Dict[str, Any]:
    """Return a county-sized GeoJSON chunk within the 4 MB web payload budget."""
    cache_key = None
    if county:
        version = store.GEOJSON_PATH.stat().st_mtime_ns
        cache_key = f"psan:counties:{version}:{county}"
        cached = await cache_get_json(cache_key)
        if cached is not None:
            return cached
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    features = store._cached_geojson_dict.get("features", [])
    if county:
        features = [
            feature
            for feature in features
            if str(feature.get("properties", {}).get("county", "")) == county
        ]
        if not features:
            raise HTTPException(status_code=404, detail=f"No UATs found for county '{county}'.")
    collection = {"type": "FeatureCollection", "features": features}
    payload_bytes = len(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )
    if payload_bytes > MAX_WEB_GEOJSON_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"GeoJSON chunk is {payload_bytes} bytes; limit is "
                f"{MAX_WEB_GEOJSON_BYTES}. Request county chunks from "
                "/api/v1/radar/geojson/counties."
            ),
        )
    if cache_key is not None:
        await cache_set_json(cache_key, collection)
    return collection


@router.get("/api/v1/radar/geojson/counties")
def get_geojson_counties() -> Dict[str, Any]:
    """Return the county chunk manifest for clients loading the national map."""
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    features = store._cached_geojson_dict.get("features", [])
    counties = sorted(
        {
            str(feature.get("properties", {}).get("county", ""))
            for feature in features
            if feature.get("properties", {}).get("county")
        }
    )
    return {
        "counties": counties,
        "uat_count": len(features),
        "data_quality": get_data_quality_metadata(),
    }


@router.get("/api/v1/radar/geothermal/perimeters")
def get_geothermal_perimeters() -> Dict[str, Any]:
    """Return official ANRM geothermal concession perimeters as GeoJSON."""
    if store._cached_geothermal_geojson is None:
        if GEOTHERMAL_GEOJSON_PATH.exists():
            store._cached_geothermal_geojson = json.loads(GEOTHERMAL_GEOJSON_PATH.read_text(encoding="utf-8"))
        else:
            return {"type": "FeatureCollection", "features": []}
    return store._cached_geothermal_geojson


def _matching_features(
    *,
    min_rvi: float,
    county: Optional[str],
    priority_tier: Optional[str],
    require_offgrid: bool,
    require_sanitation: bool,
    require_education_risk: bool,
    has_geothermal: bool,
) -> list[dict[str, Any]]:
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    matches = []
    for feature in store._cached_geojson_dict.get("features", []):
        props = feature.get("properties", {})
        rvi = props.get("rvi_score")
        if min_rvi > 0 and (rvi is None or float(rvi) < min_rvi):
            continue
        if county and str(props.get("county", "")) != county:
            continue
        if priority_tier and str(props.get("priority_tier", "")) != priority_tier:
            continue
        if require_offgrid and (props.get("i_energy") is None or float(props["i_energy"]) < 0.5):
            continue
        if require_sanitation and (props.get("i_sanitation") is None or float(props["i_sanitation"]) < 0.5):
            continue
        if require_education_risk and (props.get("i_education") is None or float(props["i_education"]) < 0.5):
            continue
        if has_geothermal and not props.get("has_geothermal"):
            continue
        matches.append(feature)
    return matches


@router.get("/api/v1/radar/filter/count")
def count_filtered_uats(
    min_rvi: float = Query(0.0, ge=0, le=100),
    county: Optional[str] = Query(None),
    priority_tier: Optional[str] = Query(None),
    require_offgrid: bool = Query(False),
    require_sanitation: bool = Query(False),
    require_education_risk: bool = Query(False),
    has_geothermal: bool = Query(False),
) -> dict[str, int]:
    """Return lightweight counts for MVT clients without shipping geometries."""
    matches = _matching_features(
        min_rvi=min_rvi, county=county, priority_tier=priority_tier,
        require_offgrid=require_offgrid, require_sanitation=require_sanitation,
        require_education_risk=require_education_risk, has_geothermal=has_geothermal,
    )
    return {"count": len(matches), "total": len(store._cached_geojson_dict.get("features", []))}


@router.get("/api/v1/radar/filter")
def filter_geojson(
    min_rvi: float = Query(0.0, ge=0, le=100, description="Minimum RVI score (0-100)"),
    county: Optional[str] = Query(None, description="Filter by county"),
    priority_tier: Optional[str] = Query(None, description="Filter by priority tier (CRITICAL, HIGH, MODERATE)"),
    require_offgrid: bool = Query(False, description="Filter for off-grid households (i_energy >= 0.5)"),
    require_sanitation: bool = Query(False, description="Filter for sanitation deficit (i_sanitation >= 0.5)"),
    require_education_risk: bool = Query(False, description="Filter for education risk (i_education >= 0.5)"),
    has_geothermal: bool = Query(False, description="Filter for UATs with active geothermal concessions"),
) -> Dict[str, Any]:
    """Return a filtered GeoJSON FeatureCollection based on multi-criteria query parameters."""
    filtered_features = _matching_features(
        min_rvi=min_rvi, county=county, priority_tier=priority_tier,
        require_offgrid=require_offgrid, require_sanitation=require_sanitation,
        require_education_risk=require_education_risk, has_geothermal=has_geothermal,
    )
    collection = {
        "type": "FeatureCollection",
        "features": filtered_features,
    }
    payload_bytes = len(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )
    if payload_bytes > MAX_WEB_GEOJSON_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Filtered GeoJSON is {payload_bytes} bytes; limit is "
                f"{MAX_WEB_GEOJSON_BYTES}. Add a county filter to reduce the response."
            ),
        )
    return collection


@router.get("/api/v1/radar/uat/{siruta}/dossier", response_model=EUProjectDossier)
async def get_uat_dossier(siruta: int) -> EUProjectDossier:
    """Generate an EU project dossier for a specific UAT using O(1) SIRUTA lookup."""
    entry = get_assessed_uat_entry_or_409(siruta)
    version = store.GEOJSON_PATH.stat().st_mtime_ns
    key = f"psan:dossier:{siruta}:{version}"
    cached = await cache_get_json(key)
    if cached is not None:
        return EUProjectDossier.model_validate(cached)
    dossier = generate_dossier_for_uat(entry["props"])
    await cache_set_json(key, dossier.model_dump(mode="json"))
    return dossier


@router.get("/api/v1/radar/uat/{siruta}/export-pdf")
def export_uat_dossier_pdf(siruta: int) -> StreamingResponse:
    """Export the EU project dossier for a UAT as a downloadable PDF."""
    entry = get_assessed_uat_entry_or_409(siruta)
    uat_props = entry["props"]

    dossier = generate_dossier_for_uat(uat_props).model_dump()
    dossier["i_marginalization"] = float(uat_props["i_marginalization"])

    pdf_buffer = build_uat_dossier_pdf(dossier)
    filename = f"fisa_fundamentare_{siruta}.pdf"
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/radar/counties/summary", response_model=CountiesSummaryResponse)
async def get_all_counties_summary() -> CountiesSummaryResponse:
    """Return aggregated statistical indicators across all 42 Romanian counties."""
    if store._cached_county_summaries is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    key = f"psan:counties:all:{store.GEOJSON_PATH.stat().st_mtime_ns}"
    cached = await cache_get_json(key)
    if cached is not None:
        return CountiesSummaryResponse.model_validate(cached)
    summary = store._cached_county_summaries
    await cache_set_json(key, summary.model_dump(mode="json"))
    return summary


@router.get("/api/v1/radar/county/{county}/summary", response_model=CountySummary)
async def get_single_county_summary(county: str) -> CountySummary:
    """Return aggregated statistical indicators for a specific county."""
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    features = [
        f for f in store._cached_geojson_dict.get("features", [])
        if str(f.get("properties", {}).get("county", "")).lower() == county.lower()
    ]
    if not features:
        raise HTTPException(status_code=404, detail=f"County '{county}' not found.")
    canonical_name = features[0]["properties"]["county"]
    key = f"psan:counties:{canonical_name}:{store.GEOJSON_PATH.stat().st_mtime_ns}"
    cached = await cache_get_json(key)
    if cached is not None:
        return CountySummary.model_validate(cached)
    summary = compute_county_summary(canonical_name, features)
    await cache_set_json(key, summary.model_dump(mode="json"))
    return summary


@router.get("/api/v1/radar/county/{county}/export-pdf")
def export_county_brief_pdf(county: str) -> StreamingResponse:
    """Generate and stream a formal ReportLab County Executive Brief PDF."""
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    features = [
        f for f in store._cached_geojson_dict.get("features", [])
        if str(f.get("properties", {}).get("county", "")).lower() == county.lower()
    ]
    if not features:
        raise HTTPException(status_code=404, detail=f"County '{county}' not found.")
    canonical_name = features[0]["properties"]["county"]
    summary = compute_county_summary(canonical_name, features)
    pdf_buffer = build_county_brief_pdf(summary, features)
    filename = f"fisa_judeteana_{canonical_name.lower().replace(' ', '_')}.pdf"
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/radar/county/{county}/export-geojson")
def export_county_geojson(county: str) -> Response:
    """Download clean, standalone GeoJSON for a specific county."""
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")
    features = [
        f for f in store._cached_geojson_dict.get("features", [])
        if str(f.get("properties", {}).get("county", "")).lower() == county.lower()
    ]
    if not features:
        raise HTTPException(status_code=404, detail=f"County '{county}' not found.")
    canonical_name = features[0]["properties"]["county"]
    payload = {
        "type": "FeatureCollection",
        "name": f"uat_vulnerability_{canonical_name}",
        "metadata": {
            "county": canonical_name,
            "uat_count": len(features),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "features": features,
    }
    filename = f"uat_{canonical_name.lower().replace(' ', '_')}.geojson"
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/radar/export/csv")
def export_radar_csv(
    county: Optional[str] = Query(None, description="Optional county filter"),
    priority_tier: Optional[str] = Query(None, description="Optional tier filter (CRITICAL, HIGH, MODERATE)"),
    min_rvi: float = Query(0.0, ge=0, le=100, description="Minimum RVI score (0-100)"),
    require_offgrid: bool = Query(False, description="Filter for off-grid households (i_energy >= 0.5)"),
    require_sanitation: bool = Query(False, description="Filter for sanitation deficit (i_sanitation >= 0.5)"),
    require_education_risk: bool = Query(False, description="Filter for education risk (i_education >= 0.5)"),
    has_geothermal: bool = Query(False, description="Filter for UATs with active geothermal concessions"),
) -> Response:
    """Stream an RFC 4180 CSV export with UTF-8 BOM for Microsoft Excel / GIS."""
    if store._cached_geojson_dict is None:
        raise HTTPException(status_code=500, detail="GeoJSON data not loaded. Check server logs.")

    features = store._cached_geojson_dict.get("features", [])
    filtered_features = []
    for feat in features:
        p = feat.get("properties", {})
        rvi = p.get("rvi_score")
        if min_rvi > 0 and (rvi is None or float(rvi) < min_rvi):
            continue
        if county and str(p.get("county", "")).lower() != county.lower():
            continue
        if priority_tier and str(p.get("priority_tier", "")).upper() != priority_tier.upper():
            continue
        if require_offgrid and (
            p.get("i_energy") is None or float(p["i_energy"]) < 0.5
        ):
            continue
        if require_sanitation and (
            p.get("i_sanitation") is None or float(p["i_sanitation"]) < 0.5
        ):
            continue
        if require_education_risk and (
            p.get("i_education") is None or float(p["i_education"]) < 0.5
        ):
            continue
        if has_geothermal and not p.get("has_geothermal"):
            continue
        filtered_features.append(feat)

    csv_data = export_uats_to_csv(filtered_features, store._siruta_index)
    suffix = f"_{county.lower()}" if county else "_national"
    filename = f"psan_radar_uats{suffix}.csv"
    return Response(
        content=csv_data.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/radar/uat/{siruta}/grant-ideas", response_model=List[GrantProjectIdea])
def get_uat_grant_ideas(siruta: int) -> List[GrantProjectIdea]:
    """Generate prioritized, engineering-backed project ideas tailored to a UAT."""
    entry = get_assessed_uat_entry_or_409(siruta)
    uat_props = entry["props"]
    dossier = generate_dossier_for_uat(uat_props).model_dump()
    dossier["i_marginalization"] = float(uat_props.get("i_marginalization", 0.45))
    return generate_grant_ideas_for_uat(dossier)


@router.post("/api/v1/radar/uat/{siruta}/grant-narrative", response_model=GrantNarrative)
@router.post("/api/v1/radar/uat/{siruta}/generate-grant-narrative", response_model=GrantNarrative)
async def generate_grant_narrative(
    siruta: int,
    funding_line: str = Query("PoIDS", description="Target EU funding programme (PoIDS, Fondul pentru Modernizare, PNRAS)"),
    idea_id: Optional[str] = Query(None, description="Optional chosen project idea ID"),
) -> GrantNarrative:
    """Draft the EU grant narrative sections for a UAT using a local LLM with deterministic fallback."""
    try:
        resolve_programme_spec(funding_line)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    entry = get_assessed_uat_entry_or_409(siruta)
    uat_props = entry["props"]

    dossier = generate_dossier_for_uat(uat_props).model_dump()
    dossier["i_marginalization"] = float(uat_props["i_marginalization"])
    return await draft_grant_narrative(dossier, funding_line=funding_line, idea_id=idea_id)


