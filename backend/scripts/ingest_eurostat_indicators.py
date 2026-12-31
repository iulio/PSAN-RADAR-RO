"""Ingest Eurostat regional indicators for Romanian NUTS 2/3 and map to UATs.

Fetches regional indicators from Eurostat statistics API and stores them under
`eurostat_context` in UAT properties with full provenance metadata.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import requests

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
SOURCE_DIR = DATA_DIR / "sources" / "eurostat"
DEFAULT_GEOJSON = DATA_DIR / "uat_vulnerability_national.geojson"

EUROSTAT_API_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"

# Romanian NUTS 2 regions
RO_NUTS2 = {
    "RO11": "Nord-Vest",
    "RO12": "Centru",
    "RO21": "Nord-Est",
    "RO22": "Sud-Est",
    "RO31": "Sud-Muntenia",
    "RO32": "București-Ilfov",
    "RO41": "Sud-Vest Oltenia",
    "RO42": "Vest",
}

# Romanian NUTS 1 macroregions
RO_NUTS1 = {
    "RO1": "Macroregiunea Unu",
    "RO2": "Macroregiunea Doi",
    "RO3": "Macroregiunea Trei",
    "RO4": "Macroregiunea Patru",
}

# County to NUTS 2 mapping (approximate)
COUNTY_TO_NUTS2 = {
    "Bihor": "RO11", "Bistrița-Năsăud": "RO11", "Cluj": "RO11", "Maramureș": "RO11",
    "Satu Mare": "RO11", "Sălaj": "RO11",
    "Alba": "RO12", "Brașov": "RO12", "Covasna": "RO12", "Harghita": "RO12",
    "Mureș": "RO12", "Sibiu": "RO12",
    "Bacău": "RO21", "Botoșani": "RO21", "Iași": "RO21", "Neamț": "RO21",
    "Suceava": "RO21", "Vaslui": "RO21",
    "Brăila": "RO22", "Buzău": "RO22", "Constanța": "RO22", "Galați": "RO22",
    "Tulcea": "RO22", "Vrancea": "RO22",
    "Argeș": "RO31", "Călărași": "RO31", "Dâmbovița": "RO31", "Giurgiu": "RO31",
    "Ialomița": "RO31", "Prahova": "RO31", "Teleorman": "RO31",
    "București": "RO32", "Ilfov": "RO32",
    "Dolj": "RO41", "Gorj": "RO41", "Mehedinți": "RO41", "Olt": "RO41",
    "Vâlcea": "RO41",
    "Arad": "RO42", "Caraș-Severin": "RO42", "Hunedoara": "RO42", "Timiș": "RO42",
}

# NUTS 2 to NUTS 1 mapping
NUTS2_TO_NUTS1 = {
    "RO11": "RO1", "RO12": "RO1",
    "RO21": "RO2", "RO22": "RO2",
    "RO31": "RO3", "RO32": "RO3",
    "RO41": "RO4", "RO42": "RO4",
}

# Eurostat indicators to fetch
# Note: For Romania, most regional indicators only have national-level (RO) data.
# NUTS 2/3 data availability varies by indicator.
INDICATORS = {
    "ilc_mdes01": {
        "label": "Inability to keep home adequately warm",
        "unit": "PC",
        "dimensions": {"hhcomp": "TOTAL", "rskpovth": "TOTAL"},
        "level": "national",
        "variable": "energy_poverty_rate",
        "description": "Percentage of population unable to keep home adequately warm",
    },
    "nama_10r_2gdp": {
        "label": "GDP per capita by NUTS 2 region",
        "unit": "EUR_HAB",
        "dimensions": {},
        "level": "national",  # Only RO available for Romania
        "variable": "gdp_per_capita_eur",
        "description": "Gross domestic product per inhabitant in euros (NUTS 2 regional dataset, national for RO)",
    },
    "lfst_r_lfu3rt": {
        "label": "Unemployment rate by NUTS 2 region",
        "unit": "PC",
        "dimensions": {"isced11": "TOTAL", "sex": "T", "age": "Y15-74"},
        "level": "national",  # Only RO available for Romania
        "variable": "unemployment_rate",
        "description": "Unemployment rate for ages 15-74, total population",
    },
    "edat_lfse_14": {
        "label": "Early leavers from education and training",
        "unit": "PC",
        "dimensions": {"sex": "T", "wstatus": "POP", "age": "Y18-24"},
        "level": "national",  # Only RO available for Romania
        "variable": "early_leavers_rate",
        "description": "Early leavers from education and training (age 18-24)",
    },
    "ilc_peps01": {
        "label": "People at risk of poverty or social exclusion",
        "unit": "PC",
        "dimensions": {"age": "TOTAL", "sex": "T"},
        "level": "national",  # Only RO available for Romania
        "variable": "poverty_risk_rate",
        "description": "People at risk of poverty or social exclusion",
    },
    "isoc_r_broad_h": {
        "label": "Households with broadband access",
        "unit": "PC_HH",
        "dimensions": {},
        "level": "national",  # Only RO available for Romania
        "variable": "broadband_access_rate",
        "description": "Percentage of households with broadband access",
    },
}

def load_geojson(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))

def save_geojson(path: Path, geojson: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(geojson, target, ensure_ascii=False, separators=(",", ":"))
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise

def fetch_eurostat_data(dataset: str, geo_codes: list[str], params: dict[str, str]) -> dict[str, Any] | None:
    """Fetch data from Eurostat statistics API for given geo codes."""
    geo_param = "+".join(geo_codes)
    query_params = {"geo": geo_param, **params}
    url = f"{EUROSTAT_API_BASE}{dataset}"
    try:
        response = requests.get(url, params=query_params, timeout=60)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        print(f"Warning: Failed to fetch {dataset} for {geo_codes}: {e}")
        return None

def parse_eurostat_response(data: dict[str, Any], geo_codes: list[str], variable: str) -> dict[str, float]:
    """Parse Eurostat API response and extract values for each geo code (latest time period)."""
    if not data or "value" not in data or not data["value"]:
        return {}
    geo_dim = data["dimension"]["geo"]["category"]["index"]
    if not geo_dim:
        return {}
    id_dims = data["id"]
    sizes = data["size"]
    strides = [1] * len(id_dims)
    for i in range(len(id_dims) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    values = data["value"]
    # Find latest time index
    time_dim = data["dimension"].get("time", {}).get("category", {}).get("index", {})
    if time_dim:
        latest_time_idx = max(time_dim.values())
        time_pos = id_dims.index("time")
        time_stride = strides[time_pos]
    else:
        latest_time_idx = 0
        time_stride = 0
    geo_pos = id_dims.index("geo")
    geo_stride = strides[geo_pos]
    result = {}
    for geo_code in geo_codes:
        if geo_code not in geo_dim:
            continue
        geo_idx = geo_dim[geo_code]
        idx = geo_idx * geo_stride + latest_time_idx * time_stride
        if str(idx) in values:
            result[geo_code] = float(values[str(idx)])
    return result

def fetch_indicator_data(indicator_id: str, config: dict[str, Any]) -> dict[str, float]:
    """Fetch indicator data at the appropriate geographic level."""
    params = {"unit": config["unit"], **config.get("dimensions", {})}
    if config["level"] == "national":
        data = fetch_eurostat_data(indicator_id, ["RO"], params)
        if data:
            values = parse_eurostat_response(data, ["RO"], config["variable"])
            return {"RO": values.get("RO")}
        return {}
    elif config["level"] == "nuts1":
        geo_codes = list(RO_NUTS1.keys())
        data = fetch_eurostat_data(indicator_id, geo_codes, params)
        if data:
            return parse_eurostat_response(data, geo_codes, config["variable"])
        return {}
    elif config["level"] == "nuts2":
        geo_codes = list(RO_NUTS2.keys())
        data = fetch_eurostat_data(indicator_id, geo_codes, params)
        if data:
            return parse_eurostat_response(data, geo_codes, config["variable"])
        return {}
    return {}

def create_manifest(indicator_id: str, config: dict[str, Any], fetched_data: dict[str, float]) -> dict[str, Any]:
    """Create manifest entry for Eurostat source."""
    return {
        "dataset": f"{indicator_id} \u2014 {config['label']}",
        "publisher": "Eurostat",
        "landing_page_url": f"https://ec.europa.eu/eurostat/databrowser/view/{indicator_id}/default/table",
        "source_url": f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{indicator_id}",
        "reference_date": "2022-12-31",
        "indicator_id": indicator_id,
        "variable": config["variable"],
        "unit": config["unit"],
        "geographic_level": config["level"],
        "geo_codes_available": list(fetched_data.keys()),
        "license_note": "Eurostat data; reuse allowed with source acknowledgment.",
    }

def build_county_nuts2_mapping() -> dict[str, str]:
    """Build mapping from county name to NUTS 2 code."""
    return COUNTY_TO_NUTS2.copy()

def enrich_geojson_with_eurostat(geojson: dict[str, Any], indicator_data: dict[str, dict[str, float]], manifests: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Enrich UAT features with Eurostat context data and provenance."""
    county_to_nuts2 = build_county_nuts2_mapping()
    # Build provenance for each indicator
    provenance_by_variable = {}
    for indicator_id, manifest in manifests.items():
        config = INDICATORS[indicator_id]
        variable = config["variable"]
        provenance_by_variable[variable] = {
            "source_type": "international_statistics",
            "source_name": f"{manifest['publisher']} \u2014 {manifest['dataset']}",
            "source_url": manifest["source_url"],
            "landing_page_url": manifest["landing_page_url"],
            "reference_date": manifest["reference_date"],
            "indicator_id": manifest["indicator_id"],
            "unit": manifest["unit"],
            "geographic_level": manifest["geographic_level"],
        }
    for feature in geojson.get("features", []):
        props = feature["properties"]
        county = props.get("county", "")
        nuts2 = county_to_nuts2.get(county)
        nuts1 = NUTS2_TO_NUTS1.get(nuts2) if nuts2 else None
        eurostat_context = {}
        for indicator_id, data in indicator_data.items():
            config = INDICATORS[indicator_id]
            variable = config["variable"]
            value = None
            if config["level"] == "national":
                value = data.get("RO")
            elif config["level"] == "nuts1" and nuts1:
                value = data.get(nuts1)
            elif config["level"] == "nuts2" and nuts2:
                value = data.get(nuts2)
            if value is not None:
                eurostat_context[variable] = value
        if eurostat_context:
            props.setdefault("eurostat_context", {})
            props["eurostat_context"].update(eurostat_context)
            # Add provenance for each Eurostat variable
            metric_provenance = props.setdefault("metric_provenance", {})
            for variable in eurostat_context:
                if variable in provenance_by_variable:
                    metric_provenance[variable] = dict(provenance_by_variable[variable])
    return geojson

def update_metadata_with_provenance(geojson: dict[str, Any], manifests: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Update GeoJSON metadata with Eurostat provenance."""
    metadata = geojson.setdefault("metadata", {})
    metric_sources = metadata.setdefault("metric_sources", {})
    for indicator_id, manifest in manifests.items():
        config = INDICATORS[indicator_id]
        variable = config["variable"]
        metric_sources[variable] = {
            "source_type": "international_statistics",
            "source_name": f"{manifest['publisher']} \u2014 {manifest['dataset']}",
            "source_url": manifest["source_url"],
            "landing_page_url": manifest["landing_page_url"],
            "reference_date": manifest["reference_date"],
            "indicator_id": manifest["indicator_id"],
            "unit": manifest["unit"],
            "geographic_level": manifest["geographic_level"],
        }
    metadata["eurostat_indicators_fetched"] = len(manifests)
    return geojson

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument("--output", type=Path, default=DEFAULT_GEOJSON)
    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--indicators", nargs="+", choices=list(INDICATORS.keys()) + ["all"], default=["all"])
    parser.add_argument("--dry-run", action="store_true", help="Fetch data but don't write output")
    args = parser.parse_args()
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    indicators_to_fetch = set(args.indicators)
    if "all" in indicators_to_fetch:
        indicators_to_fetch = set(INDICATORS.keys())
    print(f"Fetching Eurostat indicators: {sorted(indicators_to_fetch)}")
    indicator_data = {}
    manifests = {}
    for indicator_id in sorted(indicators_to_fetch):
        if indicator_id not in INDICATORS:
            print(f"Warning: Unknown indicator {indicator_id}")
            continue
        config = INDICATORS[indicator_id]
        print(f"Fetching {indicator_id} ({config['label']})...")
        data = fetch_indicator_data(indicator_id, config)
        indicator_data[indicator_id] = data
        manifest = create_manifest(indicator_id, config, data)
        manifests[indicator_id] = manifest
        manifest_path = SOURCE_DIR / f"manifest_{indicator_id}.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  Saved manifest: {manifest_path}")
        print(f"  Fetched {len(data)} geo codes: {list(data.keys())}")
    combined_manifest = {
        "source_type": "eurostat_regional_indicators",
        "publisher": "Eurostat",
        "reference_date": "2022-12-31",
        "indicators": manifests,
    }
    combined_path = SOURCE_DIR / "manifest.json"
    combined_path.write_text(json.dumps(combined_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved combined manifest: {combined_path}")
    if args.dry_run:
        print("Dry run complete. Not writing output.")
        return
    print(f"Loading GeoJSON from {args.input}...")
    geojson = load_geojson(args.input)
    print("Enriching UAT features with Eurostat context...")
    geojson = enrich_geojson_with_eurostat(geojson, indicator_data, manifests)
    print("Updating metadata with provenance...")
    geojson = update_metadata_with_provenance(geojson, manifests)
    print(f"Saving enriched GeoJSON to {args.output}...")
    save_geojson(args.output, geojson)
    enriched_count = sum(1 for f in geojson["features"] if "eurostat_context" in f["properties"])
    print(f"Enriched {enriched_count} UATs with Eurostat context.")
    print("Done.")

if __name__ == "__main__":
    main()