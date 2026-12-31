"""Build the national PSAN UAT boundary layer using official SIRUTA identifiers.

The source boundary KML is the Romanian ANCPI 2016 third-order administrative
unit release. SIRUTA names and identifiers come from INS SIRUTA 2025. The
existing regional vulnerability file is joined by county and normalized name;
its modelled values remain explicitly marked as estimates.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import requests
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
REGIONAL_VULNERABILITY_PATH = DATA_DIR / "uat_vulnerability.geojson"
OUTPUT_PATH = DATA_DIR / "uat_vulnerability_national.geojson"

SIRUTA_URL = (
    "https://data.gov.ro/dataset/06950cb3-41b7-48b8-91bb-4a329786d178/"
    "resource/2a9be5d1-f74f-40f1-b549-b6c6cfcda968/download/siruta_an_2025.csv"
)
BOUNDARIES_URL = (
    "https://data.gov.ro/dataset/0af972b1-bc90-446a-ace6-9d8d5a6625b8/"
    "resource/a02061b5-ee3a-4e3d-bcc9-727819b5ac1f/"
    "download/administrativunit3rdorder20160707.kmz"
)

EXPECTED_UAT_COUNT = 3181
SIMPLIFY_TOLERANCE_DEGREES = 0.001
MAX_WEB_GEOJSON_BYTES = 4 * 1024 * 1024
BUCHAREST_SIRUTA = 179132
KML_NS = "{http://www.opengis.net/kml/2.2}"

def _normalize_name(value: Any) -> str:
    text = "".join(
        char
        for char in unicodedata.normalize("NFD", str(value))
        if unicodedata.category(char) != "Mn"
    ).upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text).strip()
    prefixes = (
        "JUDETUL ",
        "MUNICIPIULUI ",
        "MUNICIPIUL ",
        "COMUNEI ",
        "COMUNA ",
        "ORASULUI ",
        "ORASUL ",
        "ORAS ",
    )
    for prefix in prefixes:
        if text.startswith(prefix):
            return text[len(prefix) :].strip()
    return text


def _display_name(name: str, unit_type: str) -> str:
    cleaned = " ".join(name.split()).title()
    if unit_type == "3" and not cleaned.lower().startswith("comuna "):
        return f"Comuna {cleaned}"
    return cleaned


def _display_county(name: str) -> str:
    cleaned = " ".join(name.split())
    for prefix in ("JUDEŢUL ", "JUDETUL "):
        if cleaned.upper().startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return cleaned.title()


def _parse_coordinates(coordinates_element: ET.Element | None) -> list[tuple[float, float]]:
    if coordinates_element is None or not coordinates_element.text:
        return []
    coordinates = []
    for point in coordinates_element.text.split():
        values = point.split(",")
        if len(values) >= 2:
            coordinates.append((float(values[0]), float(values[1])))
    return coordinates


def _ring_coordinates(parent: ET.Element, ring_name: str) -> list[tuple[float, float]]:
    coordinates = parent.find(
        f"{KML_NS}{ring_name}/{KML_NS}LinearRing/{KML_NS}coordinates"
    )
    return _parse_coordinates(coordinates)


def _polygon_from_kml(element: ET.Element) -> Polygon | None:
    shell = _ring_coordinates(element, "outerBoundaryIs")
    if len(shell) < 4:
        return None
    holes = []
    for inner in element.findall(f"{KML_NS}innerBoundaryIs"):
        ring = _parse_coordinates(inner.find(f"{KML_NS}LinearRing/{KML_NS}coordinates"))
        if len(ring) >= 4:
            holes.append(ring)
    return Polygon(shell, holes)


def _placemark_geometry(placemark: ET.Element):
    polygons = [
        polygon
        for element in placemark.iter(f"{KML_NS}Polygon")
        if (polygon := _polygon_from_kml(element)) is not None
    ]
    if not polygons:
        raise ValueError("ANCPI UAT record has no polygon geometry")
    geometry = unary_union(polygons)
    if not geometry.is_valid:
        geometry = make_valid(geometry)
    geometry = geometry.simplify(
        SIMPLIFY_TOLERANCE_DEGREES,
        preserve_topology=True,
    )
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("ANCPI UAT geometry is empty or invalid after simplification")
    return geometry


def _download_siruta() -> pd.DataFrame:
    response = requests.get(SIRUTA_URL, timeout=90)
    response.raise_for_status()
    # The official CSV-named resource is an XLSX workbook.
    frame = pd.read_excel(BytesIO(response.content), dtype=str)
    required = {"SIRUTA", "DENLOC", "JUD", "NIV", "TIP"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Official SIRUTA workbook is missing columns: {sorted(missing)}")
    frame = frame.fillna("")
    frame["SIRUTA"] = frame["SIRUTA"].map(lambda value: str(value).strip())
    frame["JUD"] = frame["JUD"].map(lambda value: str(value).strip())
    frame["NIV"] = frame["NIV"].map(lambda value: str(value).strip())
    return frame


def _make_uat_registry(frame: pd.DataFrame) -> tuple[dict[str, dict[str, Any]], set[str]]:
    county_rows = frame[frame["NIV"] == "1"]
    county_names = {
        row["JUD"]: {
            "name_key": _normalize_name(row["DENLOC"]),
            "display": _display_county(row["DENLOC"]),
        }
        for _, row in county_rows.iterrows()
    }
    uat_rows = frame[frame["NIV"] == "2"]
    if len(uat_rows) != EXPECTED_UAT_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_UAT_COUNT} SIRUTA level-2 UATs; got {len(uat_rows)}"
        )

    registry: dict[str, dict[str, Any]] = {}
    for _, row in uat_rows.iterrows():
        siruta = str(int(row["SIRUTA"]))
        if siruta in registry:
            raise ValueError(f"Duplicate SIRUTA code in INS source: {siruta}")
        county = county_names.get(row["JUD"])
        if not county:
            raise ValueError(f"Missing county mapping for SIRUTA {siruta}")
        registry[siruta] = {
            "siruta": int(siruta),
            "uat_name": _display_name(row["DENLOC"], row["TIP"]),
            "county": county["display"],
            "county_key": county["name_key"],
            "name_key": _normalize_name(row["DENLOC"]),
            "tip": str(row["TIP"]).strip(),
            "population": None,
            "households_total": None,
            "i_sanitation": None,
            "i_energy": None,
            "i_education": None,
            "i_marginalization": None,
            "rvi_score": None,
            "priority_tier": None,
            "assessment_status": "UNAVAILABLE",
            "ground_verified": False,
            "field_surveys_count": 0,
        }
    return registry, set(registry)


def _merge_existing_assessments(registry: dict[str, dict[str, Any]]) -> int:
    source = json.loads(REGIONAL_VULNERABILITY_PATH.read_text(encoding="utf-8"))
    lookup: dict[tuple[str, str], list[str]] = defaultdict(list)
    for siruta, record in registry.items():
        lookup[(record["county_key"], record["name_key"])].append(siruta)

    merged = 0
    for feature in source.get("features", []):
        props = feature.get("properties", {})
        key = (
            _normalize_name(props.get("county", "")),
            _normalize_name(props.get("uat_name", "")),
        )
        candidates = lookup.get(key, [])
        if len(candidates) != 1:
            raise ValueError(
                f"Regional assessment does not map uniquely to an official SIRUTA: {key}"
            )
        target = registry[candidates[0]]
        if target["assessment_status"] != "UNAVAILABLE":
            raise ValueError(f"Multiple regional assessments map to SIRUTA {target['siruta']}")
        for field in (
            "population",
            "households_total",
            "i_sanitation",
            "i_energy",
            "i_education",
            "i_marginalization",
            "rvi_score",
            "priority_tier",
        ):
            target[field] = props.get(field)
        target["ground_verified"] = bool(props.get("ground_verified"))
        target["assessment_status"] = (
            "GROUND_VERIFIED" if target["ground_verified"] else "ESTIMATED"
        )
        target["field_surveys_count"] = int(props.get("field_surveys_count") or 0)
        target["last_field_survey"] = props.get("last_field_survey")
        merged += 1
    return merged


def _merge_official_population(registry: dict[str, dict[str, Any]]) -> tuple[int, dict[str, Any]]:
    from ingest_official_indicators import (
        load_manifest,
        read_rpl2021_population,
    )

    manifest = load_manifest()
    expected = {int(siruta) for siruta in registry}
    population = read_rpl2021_population(expected_sirutas=expected)
    missing = expected - population.keys()
    if missing:
        raise ValueError(f"RPL population source lacks UATs: {sorted(missing)[:20]}")
    provenance = {
        "source_type": "official_statistics",
        "source_name": f"{manifest['publisher']} — {manifest['dataset']}",
        "source_url": manifest["source_url"],
        "landing_page_url": manifest["landing_page_url"],
        "reference_date": manifest["reference_date"],
        "source_sha256": manifest["sha256"],
    }
    available = 0
    for siruta, value in population.items():
        record = registry[str(siruta)]
        record["population"] = value
        record.setdefault("metric_provenance", {})["population"] = dict(provenance)
        available += value is not None
    return available, provenance


def _load_cached_geometries(expected_sirutas: set[str]) -> dict[str, Any] | None:
    if not OUTPUT_PATH.exists():
        return None
    try:
        data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
        cached = {}
        for feat in data.get("features", []):
            code = str(feat.get("properties", {}).get("siruta"))
            if code in expected_sirutas:
                cached[code] = shape(feat.get("geometry"))
        if len(cached) == len(expected_sirutas):
            return cached
    except Exception:
        pass
    return None


def _iter_ancpi_placemarks(kml_path: Path) -> Iterable[tuple[dict[str, str], ET.Element]]:
    for _, element in ET.iterparse(kml_path, events=("end",)):
        if element.tag == f"{KML_NS}Placemark":
            values = {
                field.attrib["name"]: (field.text or "").strip()
                for field in element.findall(f".//{KML_NS}SimpleData")
                if field.attrib.get("name")
            }
            yield values, element
            element.clear()


def _load_boundary_geometries(
    kml_path: Path,
    expected_sirutas: set[str],
) -> dict[str, Any]:
    geometries: dict[str, Any] = {}
    sector_geometries: dict[str, Any] = {}
    sector_names: set[str] = set()

    for properties, placemark in _iter_ancpi_placemarks(kml_path):
        if properties.get("natLevel") != "3rdOrder":
            continue
        siruta = properties.get("natCode", "")
        name = properties.get("Name", "")
        if siruta in expected_sirutas:
            geometry = _placemark_geometry(placemark)
            geometries.setdefault(siruta, []).append(geometry)
        elif name.upper().startswith("SECTOR "):
            geometry = _placemark_geometry(placemark)
            sector_geometries.setdefault(BUCHAREST_SIRUTA, []).append(geometry)
            sector_names.add(name.upper())

    expected_sectors = {f"SECTOR {number}" for number in range(1, 7)}
    if sector_names != expected_sectors:
        raise ValueError(f"Expected all six Bucharest sectors; found {sorted(sector_names)}")
    if str(BUCHAREST_SIRUTA) not in expected_sirutas:
        raise ValueError("INS SIRUTA source does not contain the expected Bucharest municipality")

    for code, parts in sector_geometries.items():
        geometries.setdefault(str(code), []).extend(parts)

    missing = expected_sirutas - geometries.keys()
    extra = geometries.keys() - expected_sirutas
    if missing or extra:
        raise ValueError(
            f"Boundary/SIRUTA coverage mismatch: {len(missing)} missing, "
            f"{len(extra)} unexpected; missing sample={sorted(missing)[:10]}"
        )
    return {code: unary_union(parts) for code, parts in geometries.items()}


def build_national_uat_data() -> dict[str, Any]:
    registry, expected_sirutas = _make_uat_registry(_download_siruta())
    merged = _merge_existing_assessments(registry)
    official_population_count, population_provenance = _merge_official_population(registry)
    print(
        f"Merged {merged} regional assessments; imported official population for "
        f"{official_population_count} UATs. Unobserved assessments remain UNAVAILABLE."
    )

    geometries = _load_cached_geometries(expected_sirutas)
    if geometries is None:
        print("Cached boundary layer not found or incomplete; downloading ANCPI KMZ...")
        with tempfile.NamedTemporaryFile(suffix=".kml", delete=False) as temporary:
            kml_path = Path(temporary.name)
        try:
            with requests.get(BOUNDARIES_URL, stream=True, timeout=(20, 300)) as response:
                response.raise_for_status()
                with kml_path.open("wb") as target:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            target.write(chunk)
            geometries = _load_boundary_geometries(kml_path, expected_sirutas)
        finally:
            kml_path.unlink(missing_ok=True)
    else:
        print(f"Loaded {len(geometries)} existing boundary geometries from cache.")

    features = []
    for siruta in sorted(expected_sirutas, key=int):
        record = registry[siruta]
        geometry = geometries[siruta]
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        geometry = geometry.simplify(
            SIMPLIFY_TOLERANCE_DEGREES,
            preserve_topology=True,
        )
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid or empty boundary geometry for SIRUTA {siruta}")
        features.append(
            {
                "type": "Feature",
                "id": record["siruta"],
                "properties": {
                    key: value
                    for key, value in record.items()
                    if key not in {"county_key", "name_key", "tip"}
                },
                "geometry": mapping(geometry),
            }
        )

    geojson = {
        "type": "FeatureCollection",
        "name": "romania_uat_vulnerability",
        "metadata": {
            "uat_count": len(features),
            "siruta_source": "INS SIRUTA 2025, data.gov.ro, CC BY 4.0",
            "siruta_source_url": SIRUTA_URL,
            "boundary_source": "ANCPI administrative units, 2016-07-07, OGL-ROU-1.0",
            "boundary_source_url": BOUNDARIES_URL,
            "boundary_note": (
                "The six 2016 Bucharest sector polygons are dissolved into the "
                "single Bucharest SIRUTA municipality in the 2025 registry."
            ),
            "simplification_tolerance_degrees": SIMPLIFY_TOLERANCE_DEGREES,
            "metric_sources": {"population": population_provenance},
            "assessment_note": (
                "National boundary coverage across all 3,181 UATs. Resident population is "
                "observed in INS RPL 2021 and joined by exact SIRUTA. Regional assessments "
                "are preserved; unobserved indicators and RVI remain null/UNAVAILABLE. "
                "Population is never used to infer households, infrastructure or RVI."
            ),
        },
        "features": features,
    }
    county_chunks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for feature in features:
        county_chunks[feature["properties"]["county"]].append(feature)
    chunk_sizes = {
        county: len(
            json.dumps(
                {"type": "FeatureCollection", "features": county_features},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        for county, county_features in county_chunks.items()
    }
    largest_chunk_bytes = max(chunk_sizes.values(), default=0)
    if largest_chunk_bytes > MAX_WEB_GEOJSON_BYTES:
        raise ValueError(
            f"Largest county GeoJSON chunk is {largest_chunk_bytes:,} bytes; "
            f"limit is {MAX_WEB_GEOJSON_BYTES:,} bytes."
        )
    geojson["metadata"]["county_chunk_count"] = len(chunk_sizes)
    geojson["metadata"]["largest_county_chunk_bytes"] = largest_chunk_bytes

    # Optional: Enrich with PNDR context if enabled
    if os.environ.get("INCLUDE_PNDR", "").lower() in ("1", "true", "yes"):
        try:
            from ingest_pndr_projects import parse_pndr_csv, enrich_uat_geojson, load_manifest
            pndr_manifest_path = DATA_DIR / "sources" / "pndr2020" / "manifest.json"
            pndr_csv_path = DATA_DIR / "sources" / "pndr2020" / "proiectepndr2020.csv"
            if pndr_manifest_path.exists() and pndr_csv_path.exists():
                print("Enriching with PNDR 2014-2020 context...")
                manifest = load_manifest(pndr_manifest_path)
                expected_sirutas = {int(f["properties"]["siruta"]) for f in features}
                pndr_data = parse_pndr_csv(pndr_csv_path, expected_sirutas=expected_sirutas)
                geojson = enrich_uat_geojson(geojson, pndr_data, manifest)
                print(f"PNDR enrichment complete: {geojson['metadata']['pndr_coverage']['enriched_uat_count']} UATs enriched")
            else:
                print("PNDR data files not found; skipping enrichment (run ingest_pndr_projects.py --download first)")
        except Exception as e:
            print(f"PNDR enrichment skipped: {e}")

    # Optional: Enrich with Eurostat context if enabled
    if os.environ.get("INCLUDE_EUROSTAT", "").lower() in ("1", "true", "yes"):
        try:
            from ingest_eurostat_indicators import enrich_geojson_with_eurostat
            from ingest_eurostat_indicators import fetch_indicator_data, INDICATORS, create_manifest
            import json as _json
            print("Enriching with Eurostat regional indicators...")
            SOURCE_DIR = DATA_DIR / "sources" / "eurostat"
            manifest_path = SOURCE_DIR / "manifest.json"
            # Try to load existing manifest, or fetch fresh data
            indicator_data = {}
            manifests = {}
            if manifest_path.exists():
                print("Loading existing Eurostat manifest...")
                combined_manifest = _json.loads(manifest_path.read_text(encoding="utf-8"))
                manifests = combined_manifest.get("indicators", {})
                for ind_id, manifest in manifests.items():
                    config = INDICATORS.get(ind_id)
                    if config:
                        indicator_data[ind_id] = {manifest.get("geo_codes_available", ["RO"])[0]: manifest.get("value", 0)}
            else:
                print("Fetching fresh Eurostat data...")
                for indicator_id, config in INDICATORS.items():
                    data = fetch_indicator_data(indicator_id, config)
                    indicator_data[indicator_id] = data
                    manifest = create_manifest(indicator_id, config, data)
                    manifests[indicator_id] = manifest
            geojson = enrich_geojson_with_eurostat(geojson, indicator_data, manifests)
            print(f"Eurostat enrichment complete: {geojson['metadata']['eurostat_indicators_fetched']} indicators added")
        except Exception as e:
            print(f"Eurostat enrichment skipped: {e}")

    return geojson


def main() -> None:
    geojson = build_national_uat_data()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary_path = OUTPUT_PATH.with_suffix(".geojson.tmp")
    temporary_path.write_text(
        json.dumps(geojson, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary_path.replace(OUTPUT_PATH)
    size_bytes = OUTPUT_PATH.stat().st_size
    print(f"Built {len(geojson['features'])} UAT features ({size_bytes:,} stored bytes).")
    print(
        f"{geojson['metadata']['county_chunk_count']} county chunks; largest web payload "
        f"{geojson['metadata']['largest_county_chunk_bytes']:,} bytes "
        f"(limit {MAX_WEB_GEOJSON_BYTES:,})."
    )
    print(f"Output: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
