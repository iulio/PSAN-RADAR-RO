"""Engineering, permitting, volunteer, and CSR UAT workflows."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException

from cache import get_json as cache_get_json, set_json as cache_set_json

from compliance_navigator import PermittingRoadmapResponse, build_permitting_roadmap
from engineering_sizing import (
    BOMItemModel,
    CalculateBOMRequest,
    CalculateBOMResponse,
    EngineeringParametersModel,
    calculate_bom,
)
from materials_marketplace import (
    CSRAllocationCreateRequest,
    CSRAllocationRecord,
    UATCSRMarketplaceResponse,
    allocate_csr_lot_to_uat,
    optimize_csr_materials_for_uat,
    revoke_csr_allocation,
)
from services import geospatial as store
from services.geospatial import get_assessed_uat_entry_or_409
from volunteer_dispatch import DispatchTeamRequest, DispatchTeamResponse, dispatch_optimal_team

router = APIRouter()

@router.post("/api/v1/radar/uat/{siruta}/calculate-bom", response_model=CalculateBOMResponse)
async def calculate_bom_endpoint(siruta: int, request: CalculateBOMRequest) -> CalculateBOMResponse:
    """
    Calculate deterministic engineering BOM and CAPEX for a specific intervention type.
    Uses O(1) UAT lookup to auto-populate regional irradiation and demographic defaults.
    """
    version = store.GEOJSON_PATH.stat().st_mtime_ns
    cache_key = f"psan:bom:{siruta}:{version}:{request.intervention_type.value}:{request.model_dump_json()}"
    cached = await cache_get_json(cache_key)
    if cached is not None:
        return CalculateBOMResponse.model_validate(cached)
    entry = get_assessed_uat_entry_or_409(siruta)
    uat_props = entry["props"]

    households_total = int(uat_props["households_total"])
    offgrid_pct = float(uat_props["i_energy"])
    sanitation_pct = float(uat_props["i_sanitation"])
    education_pct = float(uat_props["i_education"])
    population = int(uat_props["population"])
    county = str(uat_props["county"])

    target_households = request.target_households or max(1, int(households_total * offgrid_pct))
    connected_pe = request.connected_people_equivalent or max(5, int(population * sanitation_pct))
    student_stations = request.student_stations or max(8, int(population * 0.02 * education_pct))
    container_size = request.container_size_ft if request.container_size_ft in (20, 40) else 20

    try:
        result = calculate_bom(
            intervention_type=request.intervention_type,
            target_households=target_households,
            connected_people_equivalent=connected_pe,
            student_stations=student_stations,
            container_size_ft=container_size,
            daily_energy_per_household_kwh=request.daily_energy_per_household_kwh,
            county=county,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"BOM calculation failed: {str(exc)}") from exc

    response = CalculateBOMResponse(
        intervention_type=result.intervention_type.value,
        engineering_parameters=EngineeringParametersModel(**result.engineering_parameters.to_dict()),
        itemized_bom=[
            BOMItemModel(
                description=item.description,
                category=item.category.value,
                unit=item.unit,
                qty=item.qty,
                unit_price_eur=item.unit_price_eur,
                total_eur=item.total_eur,
            )
            for item in result.itemized_bom
        ],
        subtotal_equipment_eur=result.subtotal_equipment_eur,
        subtotal_works_labor_eur=result.subtotal_works_labor_eur,
        contingency_reserve_eur=result.contingency_reserve_eur,
        total_project_capex_eur=result.total_project_capex_eur,
    )
    await cache_set_json(cache_key, response.model_dump(mode="json"))
    return response


@router.get("/api/v1/radar/uat/{siruta}/permitting-roadmap", response_model=PermittingRoadmapResponse, tags=["Compliance & Permitting"])
def get_uat_permitting_roadmap(siruta: int) -> PermittingRoadmapResponse:
    """
    Module 1: Generate the Romanian regulatory & permitting compliance checklist
    (Legea 50/1991 Art. 11 lit. m, ANRE IIA/IIB, Apele Române NTPA-001/011, APM)
    and pre-filled administrative Markdown dossier for a UAT.
    """
    entry = get_assessed_uat_entry_or_409(siruta)
    return build_permitting_roadmap(entry["props"])


@router.post("/api/v1/radar/uat/{siruta}/dispatch-team", response_model=DispatchTeamResponse, tags=["Volunteer Dispatch"])
def dispatch_uat_volunteer_team(
    siruta: int,
    request: Optional[DispatchTeamRequest] = None,
) -> DispatchTeamResponse:
    """
    Module 2: Match the target UAT's technical requirements with the nearest
    certified EWB Romania pro bono volunteers using the geodesic Haversine formula.
    """
    entry = get_assessed_uat_entry_or_409(siruta)
    return dispatch_optimal_team(
        uat_props=entry["props"],
        centroid_lat=entry["centroid_lat"],
        centroid_lon=entry["centroid_lon"],
        request=request,
    )


@router.get("/api/v1/radar/uat/{siruta}/csr-marketplace", response_model=UATCSRMarketplaceResponse, tags=["CSR Materials Marketplace"])
def get_uat_csr_marketplace_matches(siruta: int) -> UATCSRMarketplaceResponse:
    """
    Module 3: Match corporate CSR donated equipment lots to the target UAT's
    real Engineering BOM requirements and compute road freight logistics cost and net CAPEX savings.
    """
    entry = get_assessed_uat_entry_or_409(siruta)
    return optimize_csr_materials_for_uat(
        uat_props=entry["props"],
        centroid_lat=entry["centroid_lat"],
        centroid_lon=entry["centroid_lon"],
    )


@router.post("/api/v1/radar/uat/{siruta}/csr-allocations", response_model=CSRAllocationRecord, tags=["CSR Materials Marketplace"])
def create_uat_csr_allocation(siruta: int, request: CSRAllocationCreateRequest) -> CSRAllocationRecord:
    """
    Reserve a quantity from a CSR warehouse lot for the target UAT's Bill of Materials,
    decrementing available stock in SQLite and updating net CAPEX savings.
    """
    entry = get_assessed_uat_entry_or_409(siruta)
    return allocate_csr_lot_to_uat(
        uat_props=entry["props"],
        centroid_lat=entry["centroid_lat"],
        centroid_lon=entry["centroid_lon"],
        request=request,
    )


@router.delete("/api/v1/radar/uat/{siruta}/csr-allocations/{allocation_id}", tags=["CSR Materials Marketplace"])
def delete_uat_csr_allocation(siruta: int, allocation_id: str) -> Dict[str, Any]:
    """
    Cancel a CSR material allocation for a UAT and return the reserved quantity to warehouse stock.
    """
    get_assessed_uat_entry_or_409(siruta)
    return revoke_csr_allocation(siruta=siruta, allocation_id=allocation_id)


