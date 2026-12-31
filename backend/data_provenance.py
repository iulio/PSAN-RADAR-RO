"""Metric-level provenance and coverage metadata for UAT assessments."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

ASSESSMENT_METRICS: dict[str, dict[str, str]] = {
    "population": {"label": "Populație", "unit": "persoane"},
    "households_total": {"label": "Gospodării", "unit": "gospodării"},
    "i_sanitation": {"label": "Deficit de canalizare", "unit": "% gospodării"},
    "i_energy": {"label": "Deficit energetic off-grid", "unit": "% gospodării"},
    "i_education": {"label": "Risc educațional", "unit": "%"},
    "i_marginalization": {"label": "Marginalizare", "unit": "scor"},
    "rvi_score": {"label": "Indice RVI", "unit": "puncte din 100"},
}

FIELD_SURVEY_METRICS = {
    "i_sanitation",
    "i_energy",
    "i_education",
    "rvi_score",
}


def classify_freshness(
    last_updated: Optional[str],
    max_age_days: Optional[int],
    *,
    now: Optional[datetime] = None,
) -> str:
    """Classify freshness only when both a trustworthy date and threshold exist."""
    if not last_updated or max_age_days is None:
        return "unknown"
    try:
        updated_at = datetime.fromisoformat(last_updated.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return "unknown"
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    return "stale" if (current_time - updated_at).total_seconds() > max_age_days * 86400 else "current"


def build_data_quality_metadata(
    features: list[dict[str, Any]],
    dataset_metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build country-wide indicator coverage and provenance without inferring missing facts."""
    total_count = len(features)
    status_counts: dict[str, int] = {}
    for feature in features:
        status = str(feature.get("properties", {}).get("assessment_status") or "UNKNOWN")
        status_counts[status] = status_counts.get(status, 0) + 1

    metrics: dict[str, dict[str, Any]] = {}
    for key, definition in ASSESSMENT_METRICS.items():
        available_count = sum(
            feature.get("properties", {}).get(key) is not None
            for feature in features
        )
        field_updates = [
            feature.get("properties", {}).get("last_field_survey")
            for feature in features
            if key in FIELD_SURVEY_METRICS
            and feature.get("properties", {}).get("assessment_status") == "GROUND_VERIFIED"
            and feature.get("properties", {}).get("last_field_survey")
        ]
        source_records = []
        seen_sources = set()
        for feature in features:
            properties = feature.get("properties", {})
            provenance = properties.get("metric_provenance", {}).get(key)
            if not isinstance(provenance, dict):
                continue
            identity = (
                provenance.get("source_name"),
                provenance.get("source_url"),
                provenance.get("reference_date"),
                provenance.get("source_sha256"),
            )
            if identity not in seen_sources:
                seen_sources.add(identity)
                source_records.append(provenance)
        if not source_records:
            dataset_source = (dataset_metadata or {}).get("metric_sources", {}).get(key)
            if isinstance(dataset_source, dict):
                source_records.append(dataset_source)

        unique_urls = {source.get("source_url") for source in source_records}
        unique_dates = {source.get("reference_date") for source in source_records}
        unique_types = {source.get("source_type") for source in source_records}
        metrics[key] = {
            **definition,
            "source_name": (
                source_records[0].get("source_name")
                if len(source_records) == 1
                else "Surse multiple; consultați proveniența la nivel de UAT"
                if source_records
                else "Set regional de evaluare; sursa originală nedocumentată"
            ),
            "source_url": unique_urls.pop() if len(unique_urls) == 1 else None,
            "reference_date": unique_dates.pop() if len(unique_dates) == 1 else None,
            "source_type": (
                next(iter(unique_types))
                if len(unique_types) == 1
                else "mixed"
                if unique_types
                else "undocumented"
            ),
            "sources": source_records,
            "last_updated": max(field_updates, default=None),
            "freshness": classify_freshness(None, None),
            "freshness_note": (
                "Prag de prospețime nedocumentat."
                if field_updates or source_records
                else "Data sursă și pragul de prospețime nu sunt documentate."
            ),
            "coverage": {
                "available_uat_count": available_count,
                "total_uat_count": total_count,
                "percentage": round(available_count * 100 / total_count, 1) if total_count else 0.0,
            },
            "uncertainty": "not_quantified",
            "uncertainty_note": (
                "Setul nu furnizează intervale de încredere sau o estimare numerică "
                "a incertitudinii; statutul ESTIMATED sau GROUND_VERIFIED descrie "
                "proveniența evaluării, nu precizia statistică."
            ),
        }
    assessed_count = total_count - status_counts.get("UNAVAILABLE", 0)
    return {
        "assessment_coverage": {
            "available_uat_count": assessed_count,
            "total_uat_count": total_count,
            "percentage": round(assessed_count * 100 / total_count, 1) if total_count else 0.0,
        },
        "assessment_status_counts": status_counts,
        "metrics": metrics,
        "boundaries": {
            key: value
            for key, value in (dataset_metadata or {}).items()
            if key.startswith("siruta_") or key.startswith("boundary_")
        },
    }


def build_uat_data_quality(
    properties: dict[str, Any],
    country_metadata: dict[str, Any],
) -> dict[str, Any]:
    """Attach each UAT's evidence state to the country-wide metric metadata."""
    assessment_status = properties.get("assessment_status") or "UNKNOWN"
    evidence_status = {
        "UNAVAILABLE": "unavailable",
        "ESTIMATED": "estimated",
        "GROUND_VERIFIED": "field_verified",
    }.get(assessment_status, "unknown")
    metrics = {}
    for key, metadata in country_metadata.get("metrics", {}).items():
        is_field_verified_metric = (
            key in FIELD_SURVEY_METRICS
            and assessment_status == "GROUND_VERIFIED"
            and properties.get(key) is not None
        )
        metric_last_updated = (
            properties.get("last_field_survey") if is_field_verified_metric else metadata.get("last_updated")
        )
        provenance = properties.get("metric_provenance", {}).get(key, {})
        if not isinstance(provenance, dict):
            provenance = {}
        is_official_metric = provenance.get("source_type") == "official_statistics"
        metrics[key] = {
            **metadata,
            "source_name": (
                "Sondaj de teren înregistrat"
                if is_field_verified_metric
                else provenance.get("source_name", metadata["source_name"])
            ),
            "source_url": provenance.get("source_url", metadata.get("source_url")),
            "reference_date": provenance.get("reference_date", metadata.get("reference_date")),
            "source_type": provenance.get("source_type", metadata.get("source_type")),
            "sources": [provenance] if provenance else metadata.get("sources", []),
            "last_updated": metric_last_updated,
            "freshness": classify_freshness(metric_last_updated, None),
            "freshness_note": "Pragul de prospețime nu este documentat.",
            "value_status": (
                "unavailable"
                if properties.get(key) is None
                else "field_verified"
                if is_field_verified_metric
                else "official"
                if is_official_metric
                else "estimated"
                if assessment_status in {"ESTIMATED", "GROUND_VERIFIED"}
                else evidence_status
            ),
        }
    return {
        "assessment_status": assessment_status,
        "metrics": metrics,
    }
