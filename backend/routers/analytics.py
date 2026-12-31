"""Longitudinal history and side-by-side UAT comparison."""

from __future__ import annotations

from fastapi import APIRouter, Query

from services import geospatial as store
from services.geospatial import get_uat_entry_or_404
from services.history import METRICS, get_history

router = APIRouter(prefix="/api/v1/radar", tags=["Analytics"])


@router.get("/uat/{siruta}/history")
def uat_history(siruta: int) -> dict:
    entry = get_uat_entry_or_404(siruta)
    observations = get_history(siruta)
    if not observations:
        props = entry["props"]
        observations = [{
            "siruta": siruta,
            "uat_name": props.get("uat_name"),
            "county": props.get("county"),
            "observed_at": props.get("last_field_survey") or props.get("data_reference_date"),
            "source": "CURRENT_DATASET",
            "assessment_status": props.get("assessment_status", "UNAVAILABLE"),
            **{metric: props.get(metric) for metric in METRICS},
        }]
    return {"siruta": siruta, "observations": observations, "count": len(observations)}


@router.get("/compare")
def compare_uats(siruta: list[int] = Query(..., min_length=2, max_length=6)) -> dict:
    entries = [get_uat_entry_or_404(code)["props"] for code in siruta]
    baseline = entries[0]
    return {
        "baseline_siruta": baseline["siruta"],
        "uats": [
            {
                "siruta": props["siruta"],
                "uat_name": props.get("uat_name"),
                "county": props.get("county"),
                "assessment_status": props.get("assessment_status", "UNAVAILABLE"),
                **{metric: props.get(metric) for metric in METRICS},
                "delta_from_baseline": {
                    metric: (
                        round(float(props[metric]) - float(baseline[metric]), 4)
                        if props.get(metric) is not None and baseline.get(metric) is not None
                        else None
                    )
                    for metric in METRICS
                },
            }
            for props in entries
        ],
    }
