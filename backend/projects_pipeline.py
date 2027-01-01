"""
PSAN Radar & EWB-RO Command Center — Social Projects & Grants Pipeline Router
=============================================================================

Manages the 6-stage lifecycle for active humanitarian engineering interventions:
1. TRIAGE — Initial GIS deficit detection & priority scoring
2. FIELD_SURVEY — On-site community audit & PWA ground-truth validation
3. ENGINEERING_BOM — Techno-economic sizing (SR EN 62124 / NTPA-001/011 / ISO 6346)
4. FUNDING_CSR — EU grant application & corporate CSR material matching
5. EXECUTION — Volunteer engineering deployment & site works
6. OPERATIONS_IOT — Real-time sensor monitoring & long-term maintenance
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from database import get_db

projects_router = APIRouter(prefix="/api/v1/projects", tags=["EWB Projects Pipeline"])
funding_router = APIRouter(prefix="/api/v1/funding", tags=["EWB Funding Hub"])


# =============================================================================
# PYDANTIC SCHEMAS — PROJECTS PIPELINE
# =============================================================================

PROJECT_STAGES = [
    "TRIAGE",
    "FIELD_SURVEY",
    "ENGINEERING_BOM",
    "FUNDING_CSR",
    "EXECUTION",
    "OPERATIONS_IOT",
]

INTERVENTION_TYPES = [
    "OFFGRID_PV",
    "SANITATION",
    "EDUCATION",
    "INTEGRATED",
]


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=3, description="Project title")
    siruta: int = Field(..., description="Target UAT SIRUTA code")
    uat_name: Optional[str] = Field(None, description="Name of the UAT")
    county: Optional[str] = Field(None, description="County name")
    stage: str = Field("TRIAGE", description="Project lifecycle stage")
    intervention_type: str = Field("OFFGRID_PV", description="Primary engineering domain")
    priority_tier: str = Field("HIGH", description="Priority tier: CRITICAL, HIGH, MODERATE")
    project_lead: str = Field(..., description="Assigned EWB-RO Project Lead / Lead Engineer")
    lead_phone: Optional[str] = Field(None, description="Project lead phone number")
    partner_entity: Optional[str] = Field(None, description="Partner town hall / NGO / school")
    target_households: int = Field(0, ge=0)
    target_pe: int = Field(0, ge=0)
    target_students: int = Field(0, ge=0)
    estimated_capex_eur: float = Field(0.0, ge=0)
    csr_funded_eur: float = Field(0.0, ge=0)
    grant_requested_eur: float = Field(0.0, ge=0)
    notes: Optional[str] = Field(None, description="Field notes and operational context")


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    stage: Optional[str] = None
    intervention_type: Optional[str] = None
    priority_tier: Optional[str] = None
    project_lead: Optional[str] = None
    lead_phone: Optional[str] = None
    partner_entity: Optional[str] = None
    target_households: Optional[int] = None
    target_pe: Optional[int] = None
    target_students: Optional[int] = None
    estimated_capex_eur: Optional[float] = None
    csr_funded_eur: Optional[float] = None
    grant_requested_eur: Optional[float] = None
    notes: Optional[str] = None


class ProjectResponse(BaseModel):
    project_id: str
    title: str
    siruta: int
    uat_name: str
    county: str
    stage: str
    intervention_type: str
    priority_tier: str
    project_lead: str
    lead_phone: Optional[str] = None
    partner_entity: Optional[str] = None
    target_households: int
    target_pe: int
    target_students: int
    estimated_capex_eur: float
    csr_funded_eur: float
    grant_requested_eur: float
    notes: Optional[str] = None
    created_at: str
    updated_at: str
    grants_count: int = 0
    active_grants_eur: float = 0.0


# =============================================================================
# PYDANTIC SCHEMAS — GRANTS PIPELINE
# =============================================================================

class GrantCreate(BaseModel):
    project_id: str = Field(..., description="Target EWB Project ID")
    programme_key: str = Field(..., description="Programme (e.g. PoIDS, AFM, PNRAS, AFIR, PR)")
    call_code: str = Field(..., description="Official MySMIS or ministerial call code")
    managing_authority: str = Field(..., description="e.g. MIPE, AFM, AFIR, ADR Nord-Est")
    status: str = Field("DRAFTING", description="DRAFTING, SUBMITTED, CONTRACTED, REJECTED")
    grant_amount_eur: float = Field(..., ge=0)
    uat_cofinancing_eur: float = Field(0.0, ge=0)
    csr_matching_eur: float = Field(0.0, ge=0)
    etf_score: float = Field(85.0, ge=0, le=100, description="Estimated ETF score (0-100)")
    submission_deadline: Optional[str] = None
    mysmis_code: Optional[str] = None


class GrantUpdate(BaseModel):
    programme_key: Optional[str] = None
    call_code: Optional[str] = None
    managing_authority: Optional[str] = None
    status: Optional[str] = None
    grant_amount_eur: Optional[float] = None
    uat_cofinancing_eur: Optional[float] = None
    csr_matching_eur: Optional[float] = None
    etf_score: Optional[float] = None
    submission_deadline: Optional[str] = None
    mysmis_code: Optional[str] = None


class GrantResponse(BaseModel):
    grant_id: str
    project_id: str
    programme_key: str
    call_code: str
    managing_authority: str
    status: str
    grant_amount_eur: float
    uat_cofinancing_eur: float
    csr_matching_eur: float
    etf_score: float
    submission_deadline: Optional[str] = None
    mysmis_code: Optional[str] = None
    created_at: str
    updated_at: str
    project_title: Optional[str] = None
    uat_name: Optional[str] = None
    county: Optional[str] = None


class FundingStatsResponse(BaseModel):
    total_projects: int
    total_grants: int
    total_grant_requested_eur: float
    total_csr_matching_eur: float
    total_contracted_eur: float
    avg_etf_score: float
    by_status: Dict[str, int]
    by_programme: Dict[str, float]


# =============================================================================
# HELPER: LOOK UP UAT PROPERTIES IF NOT SUPPLIED
# =============================================================================

def _lookup_uat_metadata(siruta: int) -> Dict[str, Any]:
    """Helper to retrieve UAT name, county, and priority from the in-memory or geojson registry."""
    try:
        from main import get_siruta_index
        idx = get_siruta_index()
        if siruta in idx:
            props = idx[siruta]["props"]
            return {
                "uat_name": props.get("uat_name", f"UAT {siruta}"),
                "county": props.get("county", "Necunoscut"),
                "priority_tier": props.get("priority_tier", "HIGH"),
                "population": props.get("population", 0),
            }
    except Exception:
        pass
    return {
        "uat_name": f"UAT {siruta}",
        "county": "România",
        "priority_tier": "HIGH",
        "population": 0,
    }



# =============================================================================
# PROJECTS ROUTER ENDPOINTS
# =============================================================================

@projects_router.get("", response_model=List[ProjectResponse])
def list_projects(
    stage: Optional[str] = Query(None, description="Filter by stage"),
    county: Optional[str] = Query(None, description="Filter by county"),
    intervention_type: Optional[str] = Query(None, description="Filter by intervention type"),
    search: Optional[str] = Query(None, description="Text search in title or UAT"),
) -> List[ProjectResponse]:
    """Retrieve all EWB-RO projects with optional multi-criteria filters."""
    query = """
        SELECT 
            p.*,
            (SELECT COUNT(*) FROM ewb_grants g WHERE g.project_id = p.project_id) as grants_count,
            (SELECT COALESCE(SUM(g.grant_amount_eur), 0.0) FROM ewb_grants g WHERE g.project_id = p.project_id) as active_grants_eur
        FROM ewb_projects p
        WHERE 1=1
    """
    params: List[Any] = []

    if stage:
        query += " AND p.stage = ?"
        params.append(stage.upper())
    if county:
        query += " AND LOWER(p.county) = LOWER(?)"
        params.append(county)
    if intervention_type:
        query += " AND p.intervention_type = ?"
        params.append(intervention_type.upper())
    if search:
        query += " AND (LOWER(p.title) LIKE ? OR LOWER(p.uat_name) LIKE ?)"
        s_term = f"%{search.lower()}%"
        params.extend([s_term, s_term])

    query += " ORDER BY p.updated_at DESC"

    with get_db() as db:
        rows = db.fetchall(query, tuple(params))
        return [ProjectResponse(**r) for r in rows]


def _validate_funding(capex: float, csr: float, grant: float) -> None:
    if not (0 <= csr <= capex and grant >= 0):
        raise HTTPException(
            status_code=422,
            detail="Funding must be non-negative and CSR funding cannot exceed CAPEX",
        )


@projects_router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(req: ProjectCreate) -> ProjectResponse:
    """Create a new social engineering project or promote from GIS deficit."""
    uat_meta = _lookup_uat_metadata(req.siruta)
    uat_name = req.uat_name or uat_meta["uat_name"]
    county = req.county or uat_meta["county"]
    priority_tier = req.priority_tier or uat_meta["priority_tier"]

    # Compute baseline capex estimate if not provided
    capex = req.estimated_capex_eur
    if capex <= 0.0:
        if req.intervention_type == "OFFGRID_PV":
            hh = req.target_households if req.target_households > 0 else 12
            capex = hh * 2025.0
        elif req.intervention_type == "SANITATION":
            pe = req.target_pe if req.target_pe > 0 else 150
            capex = pe * 300.0
        elif req.intervention_type == "EDUCATION":
            capex = 38400.0
        else:
            capex = 55000.0

    _validate_funding(capex, req.csr_funded_eur, req.grant_requested_eur)

    project_id = f"PRJ-RO-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()

    insert_sql = """
        INSERT INTO ewb_projects (
            project_id, title, siruta, uat_name, county, stage,
            intervention_type, priority_tier, project_lead, lead_phone,
            partner_entity, target_households, target_pe, target_students,
            estimated_capex_eur, csr_funded_eur, grant_requested_eur, notes,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = (
        project_id,
        req.title,
        req.siruta,
        uat_name,
        county,
        req.stage.upper(),
        req.intervention_type.upper(),
        priority_tier,
        req.project_lead,
        req.lead_phone or "",
        req.partner_entity or f"Primăria {uat_name}",
        req.target_households,
        req.target_pe,
        req.target_students,
        capex,
        req.csr_funded_eur,
        req.grant_requested_eur or (capex - req.csr_funded_eur),
        req.notes or "",
        now_iso,
        now_iso,
    )

    with get_db() as db:
        db.execute(insert_sql, params)
        row = db.fetchone(
            """
            SELECT 
                p.*,
                0 as grants_count,
                0.0 as active_grants_eur
            FROM ewb_projects p
            WHERE p.project_id = ?
            """,
            (project_id,),
        )
        if not row:
            raise HTTPException(status_code=500, detail="Failed to create project record")
        return ProjectResponse(**row)


@projects_router.post("/promote-uat/{siruta}", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def promote_uat_to_project(siruta: int, default_lead: str = "Ingineri Fără Frontiere România") -> ProjectResponse:
    """One-click promotion of a vulnerable UAT from the GIS Radar directly into the Project Pipeline."""
    from main import get_uat_entry_or_404
    entry = get_uat_entry_or_404(siruta)
    props = entry["props"]

    uat_name = props.get("uat_name", f"UAT {siruta}")
    county = props.get("county", "Necunoscut")
    priority_tier = props.get("priority_tier", "HIGH")
    
    # Determine best intervention based on deficits
    i_san = props.get("i_sanitation", 0.0)
    i_eng = props.get("i_energy", 0.0)
    i_edu = props.get("i_education", 0.0)

    if i_eng >= 0.40 and i_eng >= i_san:
        int_type = "OFFGRID_PV"
        title = f"Electrificare Solară Off-Grid — Comuna {uat_name} ({county})"
        target_hh = max(10, int(props.get("households_total", 500) * i_eng * 0.15))
        target_pe = 0
        target_stu = 0
        est_capex = target_hh * 2025.0
    elif i_san >= 0.45:
        int_type = "SANITATION"
        title = f"Stație Fitodepurare HSSF Ecologică — Comuna {uat_name} ({county})"
        target_hh = max(15, int(props.get("households_total", 500) * i_san * 0.10))
        target_pe = target_hh * 4
        target_stu = 0
        est_capex = target_pe * 300.0
    else:
        int_type = "EDUCATION"
        title = f"Hub EduPod NZEB & Conectivitate Digitală — {uat_name} ({county})"
        target_hh = 0
        target_pe = 0
        target_stu = max(25, int(props.get("population", 1000) * 0.05))
        est_capex = 38400.0

    req = ProjectCreate(
        title=title,
        siruta=siruta,
        uat_name=uat_name,
        county=county,
        stage="TRIAGE",
        intervention_type=int_type,
        priority_tier=priority_tier,
        project_lead=default_lead,
        partner_entity=f"Primăria Comunei {uat_name}",
        target_households=target_hh,
        target_pe=target_pe,
        target_students=target_stu,
        estimated_capex_eur=est_capex,
        notes=f"Promovat automat din GIS Radar PSAN pe baza RVI {props.get('rvi_score', 0):.1f} ({priority_tier}).",
    )
    return create_project(req)


@projects_router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str) -> ProjectResponse:
    """Retrieve full project details with grant totals."""
    query = """
        SELECT 
            p.*,
            (SELECT COUNT(*) FROM ewb_grants g WHERE g.project_id = p.project_id) as grants_count,
            (SELECT COALESCE(SUM(g.grant_amount_eur), 0.0) FROM ewb_grants g WHERE g.project_id = p.project_id) as active_grants_eur
        FROM ewb_projects p
        WHERE p.project_id = ?
    """
    with get_db() as db:
        row = db.fetchone(query, (project_id,))
        if not row:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
        return ProjectResponse(**row)


@projects_router.put("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: str, req: ProjectUpdate) -> ProjectResponse:
    """Update lifecycle stage, budget, lead, or notes for a project."""
    with get_db() as db:
        existing = db.fetchone("SELECT * FROM ewb_projects WHERE project_id = ?", (project_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")

        updates: List[str] = []
        params: List[Any] = []

        fields = req.model_dump(exclude_unset=True)
        funding = ("estimated_capex_eur", "csr_funded_eur", "grant_requested_eur")
        if any(fields.get(key) is not None for key in funding):
            _validate_funding(*(fields[key] if fields.get(key) is not None else existing[key]
                                for key in funding))
        for key, val in fields.items():
            if val is not None:
                if key == "stage":
                    val = str(val).upper()
                updates.append(f"{key} = ?")
                params.append(val)

        now_iso = datetime.now(timezone.utc).isoformat()
        updates.append("updated_at = ?")
        params.append(now_iso)

        params.append(project_id)
        update_sql = f"UPDATE ewb_projects SET {', '.join(updates)} WHERE project_id = ?"
        db.execute(update_sql, tuple(params))

        row = db.fetchone(
            """
            SELECT 
                p.*,
                (SELECT COUNT(*) FROM ewb_grants g WHERE g.project_id = p.project_id) as grants_count,
                (SELECT COALESCE(SUM(g.grant_amount_eur), 0.0) FROM ewb_grants g WHERE g.project_id = p.project_id) as active_grants_eur
            FROM ewb_projects p
            WHERE p.project_id = ?
            """,
            (project_id,),
        )
        return ProjectResponse(**row)


@projects_router.delete("/{project_id}")
def delete_project(project_id: str) -> Dict[str, Any]:
    """Delete a project and its associated grant records."""
    with get_db() as db:
        existing = db.fetchone("SELECT project_id FROM ewb_projects WHERE project_id = ?", (project_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")

        db.execute("DELETE FROM ewb_grants WHERE project_id = ?", (project_id,))
        db.execute("DELETE FROM ewb_projects WHERE project_id = ?", (project_id,))
        return {"status": "success", "message": f"Project {project_id} and associated grants deleted"}


# =============================================================================
# FUNDING HUB ENDPOINTS
# =============================================================================

@funding_router.get("/grants", response_model=List[GrantResponse])
def list_grants(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    programme_key: Optional[str] = Query(None, description="Filter by programme"),
    project_id: Optional[str] = Query(None, description="Filter by project"),
) -> List[GrantResponse]:
    """List all tracked grant applications across projects."""
    query = """
        SELECT 
            g.*,
            p.title as project_title,
            p.uat_name,
            p.county
        FROM ewb_grants g
        JOIN ewb_projects p ON g.project_id = p.project_id
        WHERE 1=1
    """
    params: List[Any] = []

    if status_filter:
        query += " AND g.status = ?"
        params.append(status_filter.upper())
    if programme_key:
        query += " AND LOWER(g.programme_key) LIKE ?"
        params.append(f"%{programme_key.lower()}%")
    if project_id:
        query += " AND g.project_id = ?"
        params.append(project_id)

    query += " ORDER BY g.updated_at DESC"

    with get_db() as db:
        rows = db.fetchall(query, tuple(params))
        return [GrantResponse(**r) for r in rows]


@funding_router.post("/grants", response_model=GrantResponse, status_code=status.HTTP_201_CREATED)
def create_grant(req: GrantCreate) -> GrantResponse:
    """Register or link a new grant application to an EWB project."""
    with get_db() as db:
        proj = db.fetchone("SELECT * FROM ewb_projects WHERE project_id = ?", (req.project_id,))
        if not proj:
            raise HTTPException(status_code=404, detail=f"Project {req.project_id} not found")

        grant_id = f"GRT-{uuid.uuid4().hex[:6].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()

        insert_sql = """
            INSERT INTO ewb_grants (
                grant_id, project_id, programme_key, call_code, managing_authority,
                status, grant_amount_eur, uat_cofinancing_eur, csr_matching_eur,
                etf_score, submission_deadline, mysmis_code, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            grant_id,
            req.project_id,
            req.programme_key,
            req.call_code,
            req.managing_authority,
            req.status.upper(),
            req.grant_amount_eur,
            req.uat_cofinancing_eur,
            req.csr_matching_eur,
            req.etf_score,
            req.submission_deadline or "",
            req.mysmis_code or "",
            now_iso,
            now_iso,
        )
        db.execute(insert_sql, params)

        # Update project grant requested total
        db.execute(
            """
            UPDATE ewb_projects 
            SET grant_requested_eur = (
                SELECT COALESCE(SUM(grant_amount_eur), 0.0) FROM ewb_grants WHERE project_id = ?
            ),
            updated_at = ?
            WHERE project_id = ?
            """,
            (req.project_id, now_iso, req.project_id),
        )

        row = db.fetchone(
            """
            SELECT 
                g.*,
                p.title as project_title,
                p.uat_name,
                p.county
            FROM ewb_grants g
            JOIN ewb_projects p ON g.project_id = p.project_id
            WHERE g.grant_id = ?
            """,
            (grant_id,),
        )
        return GrantResponse(**row)


@funding_router.put("/grants/{grant_id}", response_model=GrantResponse)
def update_grant(grant_id: str, req: GrantUpdate) -> GrantResponse:
    """Update a grant application's status, MySMIS code, ETF score, or amounts."""
    with get_db() as db:
        existing = db.fetchone("SELECT * FROM ewb_grants WHERE grant_id = ?", (grant_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Grant {grant_id} not found")

        updates: List[str] = []
        params: List[Any] = []

        fields = req.model_dump(exclude_unset=True)
        for key, val in fields.items():
            if val is not None:
                if key == "status":
                    val = str(val).upper()
                updates.append(f"{key} = ?")
                params.append(val)

        now_iso = datetime.now(timezone.utc).isoformat()
        updates.append("updated_at = ?")
        params.append(now_iso)

        params.append(grant_id)
        update_sql = f"UPDATE ewb_grants SET {', '.join(updates)} WHERE grant_id = ?"
        db.execute(update_sql, tuple(params))

        # Re-sync project grant amount
        proj_id = existing["project_id"]
        db.execute(
            """
            UPDATE ewb_projects 
            SET grant_requested_eur = (
                SELECT COALESCE(SUM(grant_amount_eur), 0.0) FROM ewb_grants WHERE project_id = ?
            ),
            updated_at = ?
            WHERE project_id = ?
            """,
            (proj_id, now_iso, proj_id),
        )

        row = db.fetchone(
            """
            SELECT 
                g.*,
                p.title as project_title,
                p.uat_name,
                p.county
            FROM ewb_grants g
            JOIN ewb_projects p ON g.project_id = p.project_id
            WHERE g.grant_id = ?
            """,
            (grant_id,),
        )
        return GrantResponse(**row)


@funding_router.delete("/grants/{grant_id}")
def delete_grant(grant_id: str) -> Dict[str, Any]:
    """Delete a grant record."""
    with get_db() as db:
        existing = db.fetchone("SELECT grant_id FROM ewb_grants WHERE grant_id = ?", (grant_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Grant {grant_id} not found")

        db.execute("DELETE FROM ewb_grants WHERE grant_id = ?", (grant_id,))
        return {"status": "success", "message": f"Grant {grant_id} removed"}


@funding_router.get("/stats", response_model=FundingStatsResponse)
def get_funding_stats() -> FundingStatsResponse:
    """Aggregated financial KPIs and pipeline summary for EWB-RO executive leadership."""
    with get_db() as db:
        proj_cnt = db.fetchone("SELECT COUNT(*) as cnt FROM ewb_projects")["cnt"]
        grant_summary = db.fetchone(
            """
            SELECT 
                COUNT(*) as total_grants,
                COALESCE(SUM(grant_amount_eur), 0.0) as total_grant_requested_eur,
                COALESCE(SUM(csr_matching_eur), 0.0) as total_csr_matching_eur,
                COALESCE(SUM(CASE WHEN status = 'CONTRACTED' THEN grant_amount_eur ELSE 0.0 END), 0.0) as total_contracted_eur,
                COALESCE(AVG(etf_score), 85.0) as avg_etf_score
            FROM ewb_grants
            """
        )

        status_rows = db.fetchall("SELECT status, COUNT(*) as cnt FROM ewb_grants GROUP BY status")
        by_status = {r["status"]: r["cnt"] for r in status_rows}

        prog_rows = db.fetchall(
            "SELECT programme_key, COALESCE(SUM(grant_amount_eur), 0.0) as total FROM ewb_grants GROUP BY programme_key"
        )
        by_programme = {r["programme_key"]: r["total"] for r in prog_rows}

        return FundingStatsResponse(
            total_projects=proj_cnt,
            total_grants=grant_summary["total_grants"],
            total_grant_requested_eur=grant_summary["total_grant_requested_eur"],
            total_csr_matching_eur=grant_summary["total_csr_matching_eur"],
            total_contracted_eur=grant_summary["total_contracted_eur"],
            avg_etf_score=round(grant_summary["avg_etf_score"], 1),
            by_status=by_status,
            by_programme=by_programme,
        )
