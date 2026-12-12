from datetime import datetime, timezone
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from data_provenance import build_data_quality_metadata, build_uat_data_quality, classify_freshness


def _feature(properties):
    return {"type": "Feature", "properties": properties}


def test_metric_coverage_is_calculated_independently_without_filling_missing_values():
    features = [
        _feature({
            "assessment_status": "UNAVAILABLE",
            "i_sanitation": None,
            "population": None,
        }),
        _feature({
            "assessment_status": "ESTIMATED",
            "i_sanitation": 0.5,
            "population": 100,
        }),
        _feature({
            "assessment_status": "GROUND_VERIFIED",
            "i_sanitation": 0.7,
            "population": 200,
            "last_field_survey": "2026-10-08T12:00:00+00:00",
        }),
    ]

    metadata = build_data_quality_metadata(
        features,
        {"boundary_source": "ANCPI 2016", "siruta_source": "INS 2025"},
    )

    assert metadata["assessment_coverage"] == {
        "available_uat_count": 2,
        "total_uat_count": 3,
        "percentage": 66.7,
    }
    assert metadata["metrics"]["i_sanitation"]["coverage"] == {
        "available_uat_count": 2,
        "total_uat_count": 3,
        "percentage": 66.7,
    }
    assert metadata["metrics"]["population"]["coverage"]["available_uat_count"] == 2
    assert metadata["metrics"]["i_sanitation"]["source_url"] is None
    assert metadata["metrics"]["i_sanitation"]["reference_date"] is None
    assert metadata["metrics"]["i_sanitation"]["freshness"] == "unknown"
    assert metadata["metrics"]["i_sanitation"]["uncertainty"] == "not_quantified"
    assert metadata["boundaries"] == {
        "boundary_source": "ANCPI 2016",
        "siruta_source": "INS 2025",
    }


def test_uat_quality_marks_only_metrics_updated_by_field_surveys_as_field_verified():
    properties = {
        "assessment_status": "GROUND_VERIFIED",
        "i_sanitation": 0.6,
        "i_energy": 0.5,
        "i_education": 0.4,
        "rvi_score": 52.0,
        "i_marginalization": 0.3,
        "last_field_survey": "2026-10-08T12:00:00+00:00",
    }
    metadata = build_data_quality_metadata([_feature(properties)])

    quality = build_uat_data_quality(properties, metadata)

    assert quality["metrics"]["i_sanitation"]["value_status"] == "field_verified"
    assert quality["metrics"]["i_sanitation"]["last_updated"] == properties["last_field_survey"]
    assert quality["metrics"]["i_sanitation"]["freshness"] == "unknown"
    assert quality["metrics"]["i_marginalization"]["value_status"] == "estimated"
    assert quality["metrics"]["i_marginalization"]["last_updated"] is None


def test_freshness_requires_an_explicit_date_and_metric_specific_threshold():
    now = datetime(2026, 10, 19, tzinfo=timezone.utc)

    assert classify_freshness(None, 365, now=now) == "unknown"
    assert classify_freshness("2026-10-18T00:00:00Z", None, now=now) == "unknown"
    assert classify_freshness("2026-10-18T00:00:00Z", 30, now=now) == "current"
    assert classify_freshness("2025-10-18T00:00:00Z", 30, now=now) == "stale"
