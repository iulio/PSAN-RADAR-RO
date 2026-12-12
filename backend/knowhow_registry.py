"""
PSAN Radar & EWB-RO Command Center — Know-How Library & Volunteer Notes Router
==============================================================================

Curates authoritative Romanian engineering standards and field blueprints:
- SR EN 62124 / I7/2011 (Solar Off-Grid & LiFePO4 BESS sizing)
- NTPA-001/011 / HG 188/2002 (Decentralized HSSF Phragmites Constructed Wetlands)
- ISO 6346 / NP 068 (Modular Intermodal Container EduPod Architecture)
- Legea 50/1991 Art. 11 lit. m & ANRE / Apele Române Permitting Blueprints
- Standard Partnership Agreement with Romanian UATs (Model Acord de Parteneriat)

Also hosts community field notes and lessons learned submitted by EWB-RO volunteers.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from database import get_db

knowhow_router = APIRouter(prefix="/api/v1/knowhow", tags=["EWB Technical Standards & Know-How"])


# =============================================================================
# PYDANTIC SCHEMAS
# =============================================================================

class KnowHowArticleSummary(BaseModel):
    article_id: str
    category: str
    title: str
    normative_ref: str
    summary: str
    author: str
    is_official: int = 1
    created_at: str


class KnowHowArticleResponse(BaseModel):
    article_id: str
    category: str
    title: str
    normative_ref: str
    summary: str
    content_markdown: str
    author: str
    is_official: int = 1
    created_at: str


class VolunteerFieldNoteCreate(BaseModel):
    article_id: Optional[str] = Field(None, description="Linked know-how article")
    project_id: Optional[str] = Field(None, description="Linked EWB project ID")
    author_name: str = Field(..., min_length=2, description="Volunteer name")
    qualification: str = Field(..., description="e.g. Inginer Constructor, Student Energetică, Voluntar")
    county: str = Field(..., description="Target county of the field experience")
    title: str = Field(..., min_length=3, description="Note headline")
    note_text: str = Field(..., min_length=10, description="Detailed practical tip or lesson learned")


class VolunteerFieldNoteResponse(BaseModel):
    note_id: str
    article_id: Optional[str] = None
    project_id: Optional[str] = None
    author_name: str
    qualification: str
    county: str
    title: str
    note_text: str
    created_at: str


# =============================================================================
# ENDPOINTS
# =============================================================================

@knowhow_router.get("/articles", response_model=List[KnowHowArticleSummary])
def list_articles(
    category: Optional[str] = Query(None, description="Filter by category (SOLAR_BESS, WATER_SANITATION, EDUPOD, LEGAL_PERMITTING)"),
    search: Optional[str] = Query(None, description="Search in title, normative_ref, or summary"),
) -> List[KnowHowArticleSummary]:
    """List all technical standards and engineering blueprints."""
    query = """
        SELECT 
            article_id, category, title, normative_ref, summary, author, is_official, created_at
        FROM knowhow_articles
        WHERE 1=1
    """
    params: List[Any] = []

    if category:
        cat_upper = category.upper()
        if cat_upper in ("EDUPOD", "EDUPOD_MODULAR"):
            query += " AND category IN ('EDUPOD', 'EDUPOD_MODULAR')"
        else:
            query += " AND category = ?"
            params.append(cat_upper)

    if search:
        query += " AND (LOWER(title) LIKE ? OR LOWER(normative_ref) LIKE ? OR LOWER(summary) LIKE ?)"
        term = f"%{search.lower()}%"
        params.extend([term, term, term])

    query += " ORDER BY is_official DESC, article_id ASC"

    with get_db() as db:
        rows = db.fetchall(query, tuple(params))
        return [KnowHowArticleSummary(**r) for r in rows]


@knowhow_router.get("/articles/{article_id}", response_model=KnowHowArticleResponse)
def get_article(article_id: str) -> KnowHowArticleResponse:
    """Retrieve full engineering standard or legal template with Markdown text."""
    query = "SELECT * FROM knowhow_articles WHERE article_id = ?"
    with get_db() as db:
        row = db.fetchone(query, (article_id,))
        if not row:
            raise HTTPException(status_code=404, detail=f"Article {article_id} not found")
        return KnowHowArticleResponse(**row)


@knowhow_router.get("/notes", response_model=List[VolunteerFieldNoteResponse])
def list_field_notes(
    article_id: Optional[str] = Query(None, description="Filter by related article"),
    project_id: Optional[str] = Query(None, description="Filter by project"),
    county: Optional[str] = Query(None, description="Filter by county"),
) -> List[VolunteerFieldNoteResponse]:
    """List peer-reviewed volunteer field notes and site lessons learned."""
    query = "SELECT * FROM volunteer_field_notes WHERE 1=1"
    params: List[Any] = []

    if article_id:
        query += " AND article_id = ?"
        params.append(article_id)
    if project_id:
        query += " AND project_id = ?"
        params.append(project_id)
    if county:
        query += " AND LOWER(county) = LOWER(?)"
        params.append(county)

    query += " ORDER BY created_at DESC"

    with get_db() as db:
        rows = db.fetchall(query, tuple(params))
        return [VolunteerFieldNoteResponse(**r) for r in rows]


@knowhow_router.post("/notes", response_model=VolunteerFieldNoteResponse, status_code=status.HTTP_201_CREATED)
def submit_field_note(req: VolunteerFieldNoteCreate) -> VolunteerFieldNoteResponse:
    """Submit a practical field observation or lesson learned from on-site deployment."""
    note_id = f"NOTE-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()

    insert_sql = """
        INSERT INTO volunteer_field_notes (
            note_id, article_id, project_id, author_name, qualification, county, title, note_text, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = (
        note_id,
        req.article_id or "",
        req.project_id or "",
        req.author_name,
        req.qualification,
        req.county,
        req.title,
        req.note_text,
        now_iso,
    )

    with get_db() as db:
        db.execute(insert_sql, params)
        row = db.fetchone("SELECT * FROM volunteer_field_notes WHERE note_id = ?", (note_id,))
        if not row:
            raise HTTPException(status_code=500, detail="Failed to record field note")
        return VolunteerFieldNoteResponse(**row)


@knowhow_router.delete("/notes/{note_id}")
def delete_field_note(note_id: str) -> Dict[str, Any]:
    """Delete a volunteer field note."""
    with get_db() as db:
        existing = db.fetchone("SELECT note_id FROM volunteer_field_notes WHERE note_id = ?", (note_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Field note {note_id} not found")

        db.execute("DELETE FROM volunteer_field_notes WHERE note_id = ?", (note_id,))
        return {"status": "success", "message": f"Field note {note_id} removed"}
