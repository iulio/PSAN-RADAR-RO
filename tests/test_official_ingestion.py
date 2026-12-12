import hashlib
import json
from pathlib import Path
import sys

import pytest
from openpyxl import Workbook

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(BACKEND_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from data_provenance import build_data_quality_metadata, build_uat_data_quality
from ingest_official_indicators import (
    clear_legacy_synthesis,
    ingest_population,
    load_manifest,
    read_rpl2021_population,
)


def _workbook(tmp_path, rows):
    path = tmp_path / "rpl.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "RPL"
    for _ in range(5):
        sheet.append([None] * 6)
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    manifest = {
        "dataset": "RPL test",
        "publisher": "INS",
        "landing_page_url": "https://example.test/rpl",
        "source_url": "https://example.test/rpl.xlsx",
        "reference_date": "2021-12-01",
        "worksheet": "RPL",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    return path, manifest


def _feature(siruta, name="Comuna Test", county="Alba", **overrides):
    properties = {
        "siruta": siruta,
        "uat_name": name,
        "county": county,
        "population": 999999,
        "households_total": 300000,
        "i_sanitation": 0.5,
        "i_energy": 0.4,
        "i_education": 0.3,
        "i_marginalization": 0.2,
        "rvi_score": 40.0,
        "priority_tier": "MODERATE",
        "assessment_status": "ESTIMATED",
        "ground_verified": False,
        "field_surveys_count": 0,
        "last_field_survey": None,
    }
    properties.update(overrides)
    return {"type": "Feature", "properties": properties, "geometry": None}


def test_rpl_population_uses_exact_unique_siruta_and_preserves_suppression(tmp_path):
    path, manifest = _workbook(tmp_path, [
        ["ALBA", 101, "COMUNA TEST", 1234, 600, 634],
        ["ALBA", 102, "SAT OMONIM", 8888, 4400, 4488],
        ["ALBA", 103, "COMUNA SUPRIMAT", "*", "*", "*"],
    ])

    population = read_rpl2021_population(path, manifest, {101, 103})

    assert population == {101: 1234, 103: None}


def test_rpl_population_rejects_duplicate_siruta_and_checksum_drift(tmp_path):
    path, manifest = _workbook(tmp_path, [
        ["ALBA", 101, "COMUNA TEST", 1234, 600, 634],
        ["ALBA", 101, "DUPLICAT", 1234, 600, 634],
    ])
    with pytest.raises(ValueError, match="duplicate RPL SIRUTA"):
        read_rpl2021_population(path, manifest, {101})

    valid_path, valid_manifest = _workbook(tmp_path, [
        ["ALBA", 101, "COMUNA TEST", 1234, 600, 634],
    ])
    with pytest.raises(ValueError, match="checksum"):
        read_rpl2021_population(valid_path, {**valid_manifest, "sha256": "0" * 64}, {101})


def test_ingestion_does_not_turn_population_coverage_into_rvi_coverage(tmp_path):
    geojson = {"type": "FeatureCollection", "features": [_feature(101)]}
    _, manifest = _workbook(tmp_path, [])
    geojson["features"][0]["properties"].update({
        "households_total": None,
        "i_sanitation": None,
        "i_energy": None,
        "i_education": None,
        "i_marginalization": None,
        "rvi_score": None,
        "priority_tier": None,
        "assessment_status": "UNAVAILABLE",
    })

    ingest_population(geojson, {101: 1234}, manifest)
    properties = geojson["features"][0]["properties"]

    assert properties["population"] == 1234
    assert properties["rvi_score"] is None
    assert properties["households_total"] is None
    assert properties["assessment_status"] == "UNAVAILABLE"
    assert properties["metric_provenance"]["population"]["reference_date"] == "2021-12-01"

    metadata = build_data_quality_metadata(geojson["features"], geojson["metadata"])
    quality = build_uat_data_quality(properties, metadata)
    assert metadata["metrics"]["population"]["source_url"] == manifest["source_url"]
    assert metadata["assessment_coverage"]["available_uat_count"] == 0
    assert quality["metrics"]["population"]["value_status"] == "official"
    assert quality["metrics"]["rvi_score"]["value_status"] == "unavailable"


def test_legacy_synthesis_cleanup_preserves_regional_and_field_records():
    synthetic = _feature(101)
    assert clear_legacy_synthesis(synthetic, regional_keys=set())
    properties = synthetic["properties"]
    assert properties["assessment_status"] == "UNAVAILABLE"
    assert all(properties[key] is None for key in (
        "population", "households_total", "i_sanitation", "i_energy",
        "i_education", "i_marginalization", "rvi_score", "priority_tier",
    ))

    regional = _feature(101)
    assert not clear_legacy_synthesis(
        regional,
        regional_keys={("ALBA", "TEST")},
    )
    assert regional["properties"]["rvi_score"] == 40.0

    surveyed = _feature(
        101,
        assessment_status="GROUND_VERIFIED",
        last_field_survey="2026-01-01T00:00:00Z",
    )
    assert not clear_legacy_synthesis(surveyed, regional_keys=set())
