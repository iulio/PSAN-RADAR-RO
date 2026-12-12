#!/usr/bin/env python3
"""
PSAN Radar — Ingest AFIR PNDR 2014-2020 Projects from data.gov.ro
=================================================================

Downloads the PNDR projects CSV from data.gov.ro, aggregates by UAT SIRUTA,
computes investment metrics by sector and measure type, and enriches the
national UAT GeoJSON with a `pndr_context` supplementary layer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
SOURCES_DIR = DATA_DIR / "sources" / "pndr2020"
DEFAULT_CSV = SOURCES_DIR / "proiectepndr2020.csv"
DEFAULT_MANIFEST = SOURCES_DIR / "manifest.json"
DEFAULT_GEOJSON = DATA_DIR / "uat_vulnerability_national.geojson"

PNDR_URL = (
    "https://data.gov.ro/dataset/a2884dcf-4709-46ca-90f0-22801d36634e/"
    "resource/e8fae8af-a928-441d-a68e-a42b494b81a7/download/proiectepndr2020.csv"
)

EXPECTED_UAT_COUNT = 3181


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    required = {"source_url", "reference_date", "sha256", "publisher", "dataset"}
    missing = required - manifest.keys()
    if missing:
        raise ValueError(f"PNDR manifest is missing fields: {sorted(missing)}")
    return manifest


def download_pndr_csv(csv_path: Path, manifest: dict[str, Any] | None = None) -> None:
    """Download PNDR CSV from data.gov.ro and verify checksum."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Downloading PNDR data from {PNDR_URL}...")
    response = requests.get(PNDR_URL, timeout=(30, 300))
    response.raise_for_status()

    content = response.content
    digest = hashlib.sha256(content).hexdigest()

    if manifest:
        if digest != manifest["sha256"]:
            raise ValueError(
                f"PNDR CSV checksum mismatch: expected {manifest['sha256']}, got {digest}"
            )

    csv_path.write_bytes(content)
    print(f"Downloaded and verified {len(content):,} bytes to {csv_path}")


def parse_pndr_csv(
    csv_path: Path,
    expected_sirutas: set[int] | None = None,
) -> dict[int, dict[str, Any]]:
    """Parse PNDR CSV and aggregate metrics by SIRUTA."""
    print(f"Parsing {csv_path}...")
    df = pd.read_csv(csv_path, dtype=str, low_memory=False)

    # Convert numeric columns
    df["siruta"] = pd.to_numeric(df["siruta"], errors="coerce").astype("Int64")
    df["valoare_cf"] = pd.to_numeric(df["valoare_cf"], errors="coerce")
    df["valoare_contractata"] = pd.to_numeric(df["valoare_contractata"], errors="coerce")
    df["valoare_platita"] = pd.to_numeric(df["valoare_platita"], errors="coerce")

    # Extract measure code from sesiune (e.g., M4.1, M6.1, M7.2)
    df["measure"] = df["sesiune"].str.extract(r"(M\d+\.\d+)")

    # Filter to expected SIRUTAs if provided
    if expected_sirutas is not None:
        df = df[df["siruta"].isin(expected_sirutas)]

    # Drop rows with invalid SIRUTA
    df = df[df["siruta"].notna()].copy()
    df["siruta"] = df["siruta"].astype(int)

    # Check for duplicate entity IDs (should be unique)
    if df.duplicated(subset=["entityid"]).any():
        raise ValueError("PNDR CSV contains duplicate entityid values")

    # Sector classification based on project title keywords
    title_lower = df["titluproiect"].str.lower()

    # Water/sewerage keywords
    water_keywords = [
        "canalizare", "apă", "apa", "epurare", "canaliza", "stație", "station",
        "uzate", "curenta", "curentă", "alimentare", "aducție", "aductie",
        "retea", "rețea", "cuvioasă", "dezură", "pluvial", "fecale",
    ]
    water_pattern = "|".join(water_keywords)
    df["is_water"] = title_lower.str.contains(water_pattern, na=False)

    # Energy keywords
    energy_keywords = [
        "energie", "gaz", "termic", "încălzire", "incalzire", "electric",
        "electricitate", "panou", "fotovoltaic", "biomasă", "biomasa",
        "termice", "calefac", "centrală termică", "centrala termica",
        "energie verde", "surse regenerabile", "biogaz", "cogenerare",
    ]
    energy_pattern = "|".join(energy_keywords)
    df["is_energy"] = title_lower.str.contains(energy_pattern, na=False)

    # Education keywords
    edu_keywords = [
        "școală", "scoala", "educație", "educatie", "grădiniță", "gradinita",
        "liceu", "universitate", "școlară", "scolara", "învățământ", "invatamant",
        "campus", "cămin", "camin", "internat", "grup școlar", "grup scolar",
        "școală generală", "scoala generala", "învățământ preuniversitar",
    ]
    edu_pattern = "|".join(edu_keywords)
    df["is_education"] = title_lower.str.contains(edu_pattern, na=False)

    # Aggregate by SIRUTA
    result: dict[int, dict[str, Any]] = {}

    for siruta, group in df.groupby("siruta"):
        siruta_int = int(siruta)

        # Total investment amounts
        total_cf = group["valoare_cf"].sum()
        total_contractata = group["valoare_contractata"].sum()
        total_platita = group["valoare_platita"].sum()

        # Project count by status
        status_counts = group["statuscurent"].value_counts().to_dict()

        # Investment by measure
        measure_investment = {}
        for measure, mgroup in group.groupby("measure"):
            if pd.notna(measure):
                measure_investment[str(measure)] = {
                    "project_count": int(len(mgroup)),
                    "valoare_cf": float(mgroup["valoare_cf"].sum()),
                    "valoare_contractata": float(mgroup["valoare_contractata"].sum()),
                    "valoare_platita": float(mgroup["valoare_platita"].sum()),
                }

        # Water/sewerage investments
        water_group = group[group["is_water"]]
        water_investment = {
            "project_count": int(len(water_group)),
            "valoare_cf": float(water_group["valoare_cf"].sum()),
            "valoare_contractata": float(water_group["valoare_contractata"].sum()),
            "valoare_platita": float(water_group["valoare_platita"].sum()),
        }

        # Energy investments
        energy_group = group[group["is_energy"]]
        energy_investment = {
            "project_count": int(len(energy_group)),
            "valoare_cf": float(energy_group["valoare_cf"].sum()),
            "valoare_contractata": float(energy_group["valoare_contractata"].sum()),
            "valoare_platita": float(energy_group["valoare_platita"].sum()),
        }

        # Education investments
        edu_group = group[group["is_education"]]
        edu_investment = {
            "project_count": int(len(edu_group)),
            "valoare_cf": float(edu_group["valoare_cf"].sum()),
            "valoare_contractata": float(edu_group["valoare_contractata"].sum()),
            "valoare_platita": float(edu_group["valoare_platita"].sum()),
        }

        # Year distribution
        year_counts = group["ansesiune"].value_counts().to_dict()

        result[siruta_int] = {
            "total_projects": int(len(group)),
            "total_investment": {
                "valoare_cf": float(total_cf),
                "valoare_contractata": float(total_contractata),
                "valoare_platita": float(total_platita),
            },
            "projects_by_status": {str(k): int(v) for k, v in status_counts.items()},
            "investment_by_measure": measure_investment,
            "water_sewerage": water_investment,
            "energy": energy_investment,
            "education": edu_investment,
            "projects_by_year": {str(k): int(v) for k, v in year_counts.items()},
        }

    print(f"Aggregated PNDR data for {len(result)} UATs")
    return result


def enrich_uat_geojson(
    geojson: dict[str, Any],
    pndr_data: dict[int, dict[str, Any]],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Enrich UAT GeoJSON with PNDR context layer."""
    features = geojson.get("features", [])
    expected = {
        int(feature["properties"]["siruta"])
        for feature in features
        if feature.get("properties", {}).get("siruta") is not None
    }
    if len(expected) != len(features):
        raise ValueError("National layer contains missing or duplicate SIRUTA identifiers")

    missing = expected - pndr_data.keys()
    if missing:
        print(f"Warning: PNDR source lacks {len(missing)} national UATs (will have empty context)")

    provenance = {
        "source_type": "eu_funding_registry",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
        "program_period": "2014-2020",
        "fund": "AFIR PNDR",
    }

    enriched_count = 0
    for feature in features:
        props = feature["properties"]
        siruta = int(props["siruta"])

        pndr_context = pndr_data.get(siruta)
        if pndr_context is not None:
            # Convert NaN to None for JSON serialization
            def clean_nan(obj):
                if isinstance(obj, float) and pd.isna(obj):
                    return None
                if isinstance(obj, dict):
                    return {k: clean_nan(v) for k, v in obj.items()}
                if isinstance(obj, list):
                    return [clean_nan(v) for v in obj]
                return obj

            pndr_context = clean_nan(pndr_context)
            props["pndr_context"] = pndr_context
            enriched_count += 1
        else:
            props["pndr_context"] = None

        # Add provenance to metric_provenance
        metric_provenance = props.setdefault("metric_provenance", {})
        metric_provenance["pndr_context"] = dict(provenance)

    metadata = geojson.setdefault("metadata", {})
    metadata["metric_sources"] = {
        **metadata.get("metric_sources", {}),
        "pndr_context": dict(provenance),
    }
    metadata["pndr_coverage"] = {
        "enriched_uat_count": enriched_count,
        "total_uat_count": len(features),
        "reference_date": manifest["reference_date"],
    }

    print(f"Enriched {enriched_count} UATs with PNDR context")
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


def create_manifest() -> dict[str, Any]:
    """Create a manifest template for the PNDR source."""
    return {
        "dataset": "Proiecte PNDR 2014-2020 - AFIR",
        "publisher": "Agentia pentru Finantarea Investitiilor Rurale (AFIR)",
        "landing_page_url": "https://data.gov.ro/dataset/a2884dcf-4709-46ca-90f0-22801d36634e",
        "source_url": PNDR_URL,
        "reference_date": "2020-12-31",
        "workbook": "proiectepndr2020.csv",
        "sha256": "PLACEHOLDER_REPLACE_AFTER_DOWNLOAD",
        "join_key": "siruta",
        "license_note": "Date deschise AFIR via data.gov.ro; licență deschisă pentru reutilizare.",
        "notes": "Se importă exclusiv proiectele al căror cod SIRUTA corespunde exact unui UAT din registrul național. Sumele sunt în RON. Proiecte classifyate pe sectoare (apă/canalizare, energie, educație) pe baza cuvintelor cheie din titlul proiectului.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--input", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument("--output", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download the CSV from data.gov.ro (verifies checksum against manifest)",
    )
    parser.add_argument(
        "--create-manifest",
        action="store_true",
        help="Create a manifest template at --manifest path",
    )
    args = parser.parse_args()

    # Handle manifest creation
    if args.create_manifest:
        manifest = create_manifest()
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Created manifest template at {args.manifest}")
        print("Download the CSV first (--download), compute sha256, then update the manifest.")
        return

    # Load or create manifest
    if args.manifest.exists():
        manifest = load_manifest(args.manifest)
    else:
        manifest = create_manifest()
        print("Manifest not found, using template (checksum will not be verified)")

    # Download if requested
    if args.download:
        download_pndr_csv(args.csv, manifest)
        # Update manifest with actual checksum
        digest = hashlib.sha256(args.csv.read_bytes()).hexdigest()
        manifest["sha256"] = digest
        args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Updated manifest with checksum: {digest}")

    # Parse and aggregate
    geojson = json.loads(args.input.read_text(encoding="utf-8"))
    expected = {int(feature["properties"]["siruta"]) for feature in geojson["features"]}

    pndr_data = parse_pndr_csv(args.csv, expected_sirutas=expected)

    # Enrich GeoJSON
    enriched = enrich_uat_geojson(geojson, pndr_data, manifest)

    # Write output atomically
    write_json_atomic(args.output, enriched)
    print(f"Wrote enriched GeoJSON to {args.output}")

    # Also update backup
    bak_path = args.output.with_suffix(".geojson.bak")
    bak_path.write_text(
        json.dumps(enriched, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Updated backup at {bak_path}")

    print(f"PNDR coverage: {enriched['metadata']['pndr_coverage']['enriched_uat_count']} / {enriched['metadata']['pndr_coverage']['total_uat_count']} UATs")


if __name__ == "__main__":
    main()