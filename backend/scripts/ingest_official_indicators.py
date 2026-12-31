"""Ingest official UAT indicators without imputing unavailable observations.

The bundled INS RPL 2021 workbook contains village and UAT records. Only exact
SIRUTA matches to the national UAT registry are imported; names are never used
as a substitute join key. Population is not used to derive households or RVI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
SOURCE_DIR = DATA_DIR / "sources" / "rpl2021"
DEFAULT_WORKBOOK = SOURCE_DIR / "Tabel-1.22.xlsx"
DEFAULT_MANIFEST = SOURCE_DIR / "manifest.json"
DEFAULT_SANITATION_WORKBOOK = SOURCE_DIR / "Tabel-2.05.xlsx"
DEFAULT_SANITATION_MANIFEST = SOURCE_DIR / "manifest_sanitation.json"
DEFAULT_ENERGY_WORKBOOK = SOURCE_DIR / "Tabel-2.07.xlsx"
DEFAULT_ENERGY_MANIFEST = SOURCE_DIR / "manifest_energy.json"
DEFAULT_EDUCATION_WORKBOOK = SOURCE_DIR / "Tabel-3.15.xlsx"
DEFAULT_EDUCATION_MANIFEST = SOURCE_DIR / "manifest_education.json"
DEFAULT_GEOJSON = DATA_DIR / "uat_vulnerability_national.geojson"
REGIONAL_GEOJSON = DATA_DIR / "uat_vulnerability.geojson"

ASSESSMENT_FIELDS = (
    "population",
    "households_total",
    "i_sanitation",
    "i_energy",
    "i_education",
    "i_marginalization",
    "rvi_score",
    "priority_tier",
)


def normalize_name(value: Any) -> str:
    text = "".join(
        character
        for character in unicodedata.normalize("NFD", str(value))
        if unicodedata.category(character) != "Mn"
    ).upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text).strip()
    for prefix in (
        "JUDETUL ",
        "MUNICIPIULUI ",
        "MUNICIPIUL ",
        "COMUNEI ",
        "COMUNA ",
        "ORASULUI ",
        "ORASUL ",
        "ORAS ",
    ):
        if text.startswith(prefix):
            return text[len(prefix) :].strip()
    return text


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    required = {"source_url", "reference_date", "sha256", "publisher", "dataset"}
    missing = required - manifest.keys()
    if missing:
        raise ValueError(f"RPL manifest is missing fields: {sorted(missing)}")
    return manifest


def read_rpl2021_population(
    workbook_path: Path = DEFAULT_WORKBOOK,
    manifest: dict[str, Any] | None = None,
    expected_sirutas: set[int] | None = None,
) -> dict[int, int | None]:
    """Return official resident population keyed by an exact UAT SIRUTA match."""
    manifest = manifest or load_manifest()
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("RPL workbook checksum does not match the source manifest")

    frame = pd.read_excel(
        workbook_path,
        sheet_name=manifest.get("worksheet", 0),
        header=None,
        skiprows=5,
        names=["county", "siruta", "name", "population", "male", "female"],
    )
    frame = frame[frame["siruta"].notna()].copy()
    numeric_sirutas = pd.to_numeric(frame["siruta"], errors="coerce")
    if numeric_sirutas.isna().any() or (numeric_sirutas % 1 != 0).any():
        raise ValueError("RPL workbook contains a non-integer SIRUTA code")
    frame["siruta"] = numeric_sirutas.astype(int)
    if expected_sirutas is not None:
        frame = frame[frame["siruta"].isin(expected_sirutas)]
    duplicated = frame[frame.duplicated("siruta", keep=False)]
    if not duplicated.empty:
        codes = sorted(duplicated["siruta"].unique().tolist())
        raise ValueError(f"Ambiguous duplicate RPL SIRUTA records: {codes[:20]}")

    population: dict[int, int | None] = {}
    for row in frame.itertuples(index=False):
        value = pd.to_numeric(pd.Series([row.population]), errors="coerce").iloc[0]
        if pd.isna(value):
            population[int(row.siruta)] = None
            continue
        if value < 0 or value % 1 != 0:
            raise ValueError(f"Invalid RPL population for SIRUTA {row.siruta}: {value}")
        population[int(row.siruta)] = int(value)
    return population


def read_rpl2021_sanitation(
    workbook_path: Path = DEFAULT_SANITATION_WORKBOOK,
    manifest: dict[str, Any] | None = None,
    expected_sirutas: set[int] | None = None,
) -> dict[int, dict[str, float | int | None] | None]:
    """Return sanitation indicators (water supply, sewerage connection rates) keyed by SIRUTA.

    Expected RPL 2021 table structure (e.g., Tabel-2.05 - Locuințe după tipul de instalații sanitare):
    - Columns: județ, SIRUTA, localitate, total_locuințe, cu_apa_curentă, cu_canalizare, cu_grup_epurare
    - Returns dict with: households_total, water_supply_rate, sewerage_connection_rate
    """
    manifest = manifest or load_manifest(DEFAULT_SANITATION_MANIFEST)
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("RPL sanitation workbook checksum does not match the source manifest")

    # Try to find the correct sheet and header row
    sheet_name = manifest.get("worksheet", 0)
    header_row = manifest.get("header_row", 5)

    frame = pd.read_excel(
        workbook_path,
        sheet_name=sheet_name,
        header=None,
        skiprows=header_row,
        names=manifest.get("column_names", ["county", "siruta", "name", "total_dwellings", "with_water", "with_sewerage", "with_treatment"]),
    )
    frame = frame[frame["siruta"].notna()].copy()
    numeric_sirutas = pd.to_numeric(frame["siruta"], errors="coerce")
    if numeric_sirutas.isna().any() or (numeric_sirutas % 1 != 0).any():
        raise ValueError("RPL sanitation workbook contains a non-integer SIRUTA code")
    frame["siruta"] = numeric_sirutas.astype(int)
    if expected_sirutas is not None:
        frame = frame[frame["siruta"].isin(expected_sirutas)]
    duplicated = frame[frame.duplicated("siruta", keep=False)]
    if not duplicated.empty:
        codes = sorted(duplicated["siruta"].unique().tolist())
        raise ValueError(f"Ambiguous duplicate RPL sanitation SIRUTA records: {codes[:20]}")

    sanitation: dict[int, dict[str, float | int | None] | None] = {}
    for row in frame.itertuples(index=False):
        siruta = int(row.siruta)
        total = pd.to_numeric(pd.Series([row.total_dwellings]), errors="coerce").iloc[0]
        with_water = pd.to_numeric(pd.Series([row.with_water]), errors="coerce").iloc[0]
        with_sewerage = pd.to_numeric(pd.Series([row.with_sewerage]), errors="coerce").iloc[0]

        if pd.isna(total) or total <= 0:
            sanitation[siruta] = None
            continue

        if pd.isna(with_water) or pd.isna(with_sewerage):
            sanitation[siruta] = None
            continue

        if with_water < 0 or with_water > total or with_sewerage < 0 or with_sewerage > total:
            raise ValueError(f"Invalid sanitation values for SIRUTA {siruta}: water={with_water}, sewerage={with_sewerage}, total={total}")

        water_rate = float(with_water) / float(total)
        sewerage_rate = float(with_sewerage) / float(total)
        sanitation[siruta] = {
            "households_total": int(total),
            "water_supply_rate": water_rate,
            "sewerage_connection_rate": sewerage_rate,
            "i_sanitation": 1.0 - sewerage_rate,  # deficit = 1 - connection_rate
        }
    return sanitation


def read_rpl2021_energy(
    workbook_path: Path = DEFAULT_ENERGY_WORKBOOK,
    manifest: dict[str, Any] | None = None,
    expected_sirutas: set[int] | None = None,
) -> dict[int, dict[str, float | int | None] | None]:
    """Return energy indicators (natural gas grid connection) keyed by SIRUTA.

    Expected RPL 2021 table structure (e.g., Tabel-2.07 - Locuințe după sursa de energie pentru încălzire):
    - Columns: județ, SIRUTA, localitate, total_locuințe, cu_gaz_natural, cu_electricitate, cu_lemne, etc.
    - Returns dict with: households_total, gas_connection_rate, i_energy (off-grid proxy)
    """
    manifest = manifest or load_manifest(DEFAULT_ENERGY_MANIFEST)
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("RPL energy workbook checksum does not match the source manifest")

    sheet_name = manifest.get("worksheet", 0)
    header_row = manifest.get("header_row", 5)

    frame = pd.read_excel(
        workbook_path,
        sheet_name=sheet_name,
        header=None,
        skiprows=header_row,
        names=manifest.get("column_names", ["county", "siruta", "name", "total_dwellings", "with_gas", "with_electricity", "with_wood", "other"]),
    )
    frame = frame[frame["siruta"].notna()].copy()
    numeric_sirutas = pd.to_numeric(frame["siruta"], errors="coerce")
    if numeric_sirutas.isna().any() or (numeric_sirutas % 1 != 0).any():
        raise ValueError("RPL energy workbook contains a non-integer SIRUTA code")
    frame["siruta"] = numeric_sirutas.astype(int)
    if expected_sirutas is not None:
        frame = frame[frame["siruta"].isin(expected_sirutas)]
    duplicated = frame[frame.duplicated("siruta", keep=False)]
    if not duplicated.empty:
        codes = sorted(duplicated["siruta"].unique().tolist())
        raise ValueError(f"Ambiguous duplicate RPL energy SIRUTA records: {codes[:20]}")

    energy: dict[int, dict[str, float | int | None] | None] = {}
    for row in frame.itertuples(index=False):
        siruta = int(row.siruta)
        total = pd.to_numeric(pd.Series([row.total_dwellings]), errors="coerce").iloc[0]
        with_gas = pd.to_numeric(pd.Series([row.with_gas]), errors="coerce").iloc[0]

        if pd.isna(total) or total <= 0:
            energy[siruta] = None
            continue

        if pd.isna(with_gas):
            energy[siruta] = None
            continue

        if with_gas < 0 or with_gas > total:
            raise ValueError(f"Invalid gas connection for SIRUTA {siruta}: gas={with_gas}, total={total}")

        gas_rate = float(with_gas) / float(total)
        # i_energy: off-grid vulnerability proxy (no gas connection = higher vulnerability)
        # This is a proxy - actual off-grid would be no electricity, but gas is a good infrastructure indicator
        energy[siruta] = {
            "households_total": int(total),
            "gas_connection_rate": gas_rate,
            "i_energy": 1.0 - gas_rate,  # deficit proxy
        }
    return energy


def read_rpl2021_education(
    workbook_path: Path = DEFAULT_EDUCATION_WORKBOOK,
    manifest: dict[str, Any] | None = None,
    expected_sirutas: set[int] | None = None,
) -> dict[int, dict[str, float | int | None] | None]:
    """Return education indicators (school enrollment) keyed by SIRUTA.

    Expected RPL 2021 table structure (e.g., Tabel-3.15 - Populația rezidentă după nivelul de instruire):
    - Columns: județ, SIRUTA, localitate, populație_7plus, fără_școală, primar, gimnazial, liceal, superior
    - Returns dict with: population_school_age, enrollment_rate, i_education (dropout risk proxy)
    """
    manifest = manifest or load_manifest(DEFAULT_EDUCATION_MANIFEST)
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("RPL education workbook checksum does not match the source manifest")

    sheet_name = manifest.get("worksheet", 0)
    header_row = manifest.get("header_row", 5)

    frame = pd.read_excel(
        workbook_path,
        sheet_name=sheet_name,
        header=None,
        skiprows=header_row,
        names=manifest.get("column_names", ["county", "siruta", "name", "pop_7plus", "no_school", "primary", "gymnasium", "high_school", "higher"]),
    )
    frame = frame[frame["siruta"].notna()].copy()
    numeric_sirutas = pd.to_numeric(frame["siruta"], errors="coerce")
    if numeric_sirutas.isna().any() or (numeric_sirutas % 1 != 0).any():
        raise ValueError("RPL education workbook contains a non-integer SIRUTA code")
    frame["siruta"] = numeric_sirutas.astype(int)
    if expected_sirutas is not None:
        frame = frame[frame["siruta"].isin(expected_sirutas)]
    duplicated = frame[frame.duplicated("siruta", keep=False)]
    if not duplicated.empty:
        codes = sorted(duplicated["siruta"].unique().tolist())
        raise ValueError(f"Ambiguous duplicate RPL education SIRUTA records: {codes[:20]}")

    education: dict[int, dict[str, float | int | None] | None] = {}
    for row in frame.itertuples(index=False):
        siruta = int(row.siruta)
        pop_7plus = pd.to_numeric(pd.Series([row.pop_7plus]), errors="coerce").iloc[0]
        no_school = pd.to_numeric(pd.Series([row.no_school]), errors="coerce").iloc[0]
        primary = pd.to_numeric(pd.Series([row.primary]), errors="coerce").iloc[0]
        gymnasium = pd.to_numeric(pd.Series([row.gymnasium]), errors="coerce").iloc[0]
        high_school = pd.to_numeric(pd.Series([row.high_school]), errors="coerce").iloc[0]
        higher = pd.to_numeric(pd.Series([row.higher]), errors="coerce").iloc[0]

        if pd.isna(pop_7plus) or pop_7plus <= 0:
            education[siruta] = None
            continue

        # Calculate enrolled population (at least primary education)
        enrolled = 0
        for val in [primary, gymnasium, high_school, higher]:
            if not pd.isna(val):
                enrolled += int(val)

        # i_education: dropout risk proxy = 1 - (enrolled / pop_7plus)
        # Higher value = higher risk (more people with no/low education)
        enrollment_rate = enrolled / float(pop_7plus) if pop_7plus > 0 else 0.0
        education[siruta] = {
            "population_school_age": int(pop_7plus),
            "enrollment_rate": enrollment_rate,
            "i_education": 1.0 - enrollment_rate,
        }
    return education


def regional_assessment_keys(path: Path = REGIONAL_GEOJSON) -> set[tuple[str, str]]:
    source = json.loads(path.read_text(encoding="utf-8"))
    return {
        (
            normalize_name(feature.get("properties", {}).get("county", "")),
            normalize_name(feature.get("properties", {}).get("uat_name", "")),
        )
        for feature in source.get("features", [])
    }


def clear_legacy_synthesis(feature: dict[str, Any], regional_keys: set[tuple[str, str]]) -> bool:
    """Remove only generated baselines, retaining regional and field-survey records."""
    properties = feature["properties"]
    key = (normalize_name(properties.get("county", "")), normalize_name(properties.get("uat_name", "")))
    if key in regional_keys or (
        properties.get("assessment_status") == "GROUND_VERIFIED"
        and properties.get("last_field_survey")
    ):
        return False
    for field in ASSESSMENT_FIELDS:
        properties[field] = None
    properties["assessment_status"] = "UNAVAILABLE"
    properties["ground_verified"] = False
    properties["field_surveys_count"] = 0
    properties["last_field_survey"] = None
    provenance = properties.get("metric_provenance")
    if isinstance(provenance, dict):
        for field in ASSESSMENT_FIELDS:
            provenance.pop(field, None)
    return True


def ingest_population(
    geojson: dict[str, Any],
    population: dict[int, int | None],
    manifest: dict[str, Any],
    *,
    remove_legacy_synthesis: bool = False,
) -> dict[str, Any]:
    features = geojson.get("features", [])
    expected = {
        int(feature["properties"]["siruta"])
        for feature in features
        if feature.get("properties", {}).get("siruta") is not None
    }
    if len(expected) != len(features):
        raise ValueError("National layer contains missing or duplicate SIRUTA identifiers")
    missing = expected - population.keys()
    if missing:
        raise ValueError(f"RPL source lacks {len(missing)} national UATs: {sorted(missing)[:20]}")

    provenance = {
        "source_type": "official_statistics",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
    }
    cleared = 0
    imported = 0
    regional_keys = regional_assessment_keys() if remove_legacy_synthesis else set()
    for feature in features:
        if remove_legacy_synthesis and clear_legacy_synthesis(feature, regional_keys):
            cleared += 1
        properties = feature["properties"]
        siruta = int(properties["siruta"])
        value = population[siruta]
        properties["population"] = value
        if value is not None:
            imported += 1
        metric_provenance = properties.setdefault("metric_provenance", {})
        metric_provenance["population"] = dict(provenance)

    metadata = geojson.setdefault("metadata", {})
    metadata["metric_sources"] = {
        **metadata.get("metric_sources", {}),
        "population": dict(provenance),
    }
    metadata["official_population_coverage"] = {
        "available_uat_count": imported,
        "total_uat_count": len(features),
        "reference_date": manifest["reference_date"],
    }
    metadata["legacy_synthetic_assessments_removed"] = cleared
    metadata["assessment_note"] = (
        "Populația rezidentă provine din INS RPL 2021 prin potrivire exactă SIRUTA. "
        "Indicatorii și scorul RVI lipsă rămân null/UNAVAILABLE; populația nu este "
        "folosită pentru a deduce gospodării, infrastructură sau vulnerabilitate."
    )
    return geojson


def ingest_sanitation(
    geojson: dict[str, Any],
    sanitation: dict[int, dict[str, float | int | None] | None],
    manifest: dict[str, Any],
    *,
    remove_legacy_synthesis: bool = False,
) -> dict[str, Any]:
    features = geojson.get("features", [])
    expected = {
        int(feature["properties"]["siruta"])
        for feature in features
        if feature.get("properties", {}).get("siruta") is not None
    }
    if len(expected) != len(features):
        raise ValueError("National layer contains missing or duplicate SIRUTA identifiers")
    missing = expected - sanitation.keys()
    if missing:
        raise ValueError(f"RPL sanitation source lacks {len(missing)} national UATs: {sorted(missing)[:20]}")

    provenance = {
        "source_type": "official_statistics",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
    }
    cleared = 0
    imported = 0
    regional_keys = regional_assessment_keys() if remove_legacy_synthesis else set()
    for feature in features:
        if remove_legacy_synthesis and clear_legacy_synthesis(feature, regional_keys):
            cleared += 1
        properties = feature["properties"]
        siruta = int(properties["siruta"])
        data = sanitation[siruta]
        if data is not None:
            properties["households_total"] = data.get("households_total")
            properties["i_sanitation"] = data.get("i_sanitation")
            imported += 1
        metric_provenance = properties.setdefault("metric_provenance", {})
        metric_provenance["i_sanitation"] = dict(provenance)
        metric_provenance["households_total"] = dict(provenance)

    metadata = geojson.setdefault("metadata", {})
    metadata["metric_sources"] = {
        **metadata.get("metric_sources", {}),
        "i_sanitation": dict(provenance),
        "households_total": dict(provenance),
    }
    metadata["official_sanitation_coverage"] = {
        "available_uat_count": imported,
        "total_uat_count": len(features),
        "reference_date": manifest["reference_date"],
    }
    metadata["legacy_synthetic_assessments_removed"] = metadata.get("legacy_synthetic_assessments_removed", 0) + cleared
    return geojson


def ingest_energy(
    geojson: dict[str, Any],
    energy: dict[int, dict[str, float | int | None] | None],
    manifest: dict[str, Any],
    *,
    remove_legacy_synthesis: bool = False,
) -> dict[str, Any]:
    features = geojson.get("features", [])
    expected = {
        int(feature["properties"]["siruta"])
        for feature in features
        if feature.get("properties", {}).get("siruta") is not None
    }
    if len(expected) != len(features):
        raise ValueError("National layer contains missing or duplicate SIRUTA identifiers")
    missing = expected - energy.keys()
    if missing:
        raise ValueError(f"RPL energy source lacks {len(missing)} national UATs: {sorted(missing)[:20]}")

    provenance = {
        "source_type": "official_statistics",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
    }
    cleared = 0
    imported = 0
    regional_keys = regional_assessment_keys() if remove_legacy_synthesis else set()
    for feature in features:
        if remove_legacy_synthesis and clear_legacy_synthesis(feature, regional_keys):
            cleared += 1
        properties = feature["properties"]
        siruta = int(properties["siruta"])
        data = energy[siruta]
        if data is not None:
            # Use households_total from energy if not already set
            if properties.get("households_total") is None:
                properties["households_total"] = data.get("households_total")
            properties["i_energy"] = data.get("i_energy")
            imported += 1
        metric_provenance = properties.setdefault("metric_provenance", {})
        metric_provenance["i_energy"] = dict(provenance)

    metadata = geojson.setdefault("metadata", {})
    metadata["metric_sources"] = {
        **metadata.get("metric_sources", {}),
        "i_energy": dict(provenance),
    }
    metadata["official_energy_coverage"] = {
        "available_uat_count": imported,
        "total_uat_count": len(features),
        "reference_date": manifest["reference_date"],
    }
    metadata["legacy_synthetic_assessments_removed"] = metadata.get("legacy_synthetic_assessments_removed", 0) + cleared
    return geojson


def ingest_education(
    geojson: dict[str, Any],
    education: dict[int, dict[str, float | int | None] | None],
    manifest: dict[str, Any],
    *,
    remove_legacy_synthesis: bool = False,
) -> dict[str, Any]:
    features = geojson.get("features", [])
    expected = {
        int(feature["properties"]["siruta"])
        for feature in features
        if feature.get("properties", {}).get("siruta") is not None
    }
    if len(expected) != len(features):
        raise ValueError("National layer contains missing or duplicate SIRUTA identifiers")
    missing = expected - education.keys()
    if missing:
        raise ValueError(f"RPL education source lacks {len(missing)} national UATs: {sorted(missing)[:20]}")

    provenance = {
        "source_type": "official_statistics",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
    }
    cleared = 0
    imported = 0
    regional_keys = regional_assessment_keys() if remove_legacy_synthesis else set()
    for feature in features:
        if remove_legacy_synthesis and clear_legacy_synthesis(feature, regional_keys):
            cleared += 1
        properties = feature["properties"]
        siruta = int(properties["siruta"])
        data = education[siruta]
        if data is not None:
            properties["i_education"] = data.get("i_education")
            imported += 1
        metric_provenance = properties.setdefault("metric_provenance", {})
        metric_provenance["i_education"] = dict(provenance)

    metadata = geojson.setdefault("metadata", {})
    metadata["metric_sources"] = {
        **metadata.get("metric_sources", {}),
        "i_education": dict(provenance),
    }
    metadata["official_education_coverage"] = {
        "available_uat_count": imported,
        "total_uat_count": len(features),
        "reference_date": manifest["reference_date"],
    }
    metadata["legacy_synthetic_assessments_removed"] = metadata.get("legacy_synthetic_assessments_removed", 0) + cleared
    return geojson


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(payload, target, ensure_ascii=False, separators=(",", ":"))
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--sanitation-workbook", type=Path, default=DEFAULT_SANITATION_WORKBOOK)
    parser.add_argument("--sanitation-manifest", type=Path, default=DEFAULT_SANITATION_MANIFEST)
    parser.add_argument("--energy-workbook", type=Path, default=DEFAULT_ENERGY_WORKBOOK)
    parser.add_argument("--energy-manifest", type=Path, default=DEFAULT_ENERGY_MANIFEST)
    parser.add_argument("--education-workbook", type=Path, default=DEFAULT_EDUCATION_WORKBOOK)
    parser.add_argument("--education-manifest", type=Path, default=DEFAULT_EDUCATION_MANIFEST)
    parser.add_argument("--input", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument("--output", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument(
        "--indicators",
        nargs="+",
        choices=["population", "sanitation", "energy", "education", "all"],
        default=["population"],
        help="Which indicators to ingest (default: population only). Use 'all' for all indicators.",
    )
    parser.add_argument(
        "--remove-legacy-synthesis",
        action="store_true",
        help="Clear generated baselines outside the regional source; preserve regional and field-survey records.",
    )
    args = parser.parse_args()

    geojson = json.loads(args.input.read_text(encoding="utf-8"))
    expected = {int(feature["properties"]["siruta"]) for feature in geojson["features"]}

    # Determine which indicators to ingest
    indicators_to_ingest = set(args.indicators)
    if "all" in indicators_to_ingest:
        indicators_to_ingest = {"population", "sanitation", "energy", "education"}

    remove_legacy = args.remove_legacy_synthesis

    # Ingest population (always first if requested, as it may clear legacy)
    if "population" in indicators_to_ingest:
        manifest = load_manifest(args.manifest)
        population = read_rpl2021_population(args.workbook, manifest, expected)
        ingest_population(
            geojson,
            population,
            manifest,
            remove_legacy_synthesis=remove_legacy,
        )
        print(json.dumps(geojson["metadata"]["official_population_coverage"], ensure_ascii=False))
        remove_legacy = False  # Only clear legacy once

    # Ingest sanitation
    if "sanitation" in indicators_to_ingest:
        manifest = load_manifest(args.sanitation_manifest)
        sanitation = read_rpl2021_sanitation(args.sanitation_workbook, manifest, expected)
        ingest_sanitation(
            geojson,
            sanitation,
            manifest,
            remove_legacy_synthesis=remove_legacy,
        )
        print(json.dumps(geojson["metadata"]["official_sanitation_coverage"], ensure_ascii=False))
        remove_legacy = False

    # Ingest energy
    if "energy" in indicators_to_ingest:
        manifest = load_manifest(args.energy_manifest)
        energy = read_rpl2021_energy(args.energy_workbook, manifest, expected)
        ingest_energy(
            geojson,
            energy,
            manifest,
            remove_legacy_synthesis=remove_legacy,
        )
        print(json.dumps(geojson["metadata"]["official_energy_coverage"], ensure_ascii=False))
        remove_legacy = False

    # Ingest education
    if "education" in indicators_to_ingest:
        manifest = load_manifest(args.education_manifest)
        education = read_rpl2021_education(args.education_workbook, manifest, expected)
        ingest_education(
            geojson,
            education,
            manifest,
            remove_legacy_synthesis=remove_legacy,
        )
        print(json.dumps(geojson["metadata"]["official_education_coverage"], ensure_ascii=False))

    write_json_atomic(args.output, geojson)
    print(f"Legacy synthetic assessments removed: {geojson['metadata'].get('legacy_synthetic_assessments_removed', 0)}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
