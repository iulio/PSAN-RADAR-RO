"""
PSAN Radar & EWB-RO Command Center — Central Database Engine
============================================================

Supports PostgreSQL in Docker (via DATABASE_URL or environment variables)
with an automatic, zero-configuration fallback to SQLite in
`backend/data/ewb_command_center.db` for local standalone development and CI tests.

Maintains relational schemas for:
- `ewb_projects` (Active social projects pipeline across 6 lifecycle stages)
- `ewb_grants` (Grant applications, co-financing, MySMIS tracking)
- `knowhow_articles` (Authoritative technical standards & blueprints)
- `volunteer_field_notes` (Peer-reviewed notes & practical field tips from volunteers)
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
import uuid

# =============================================================================
# DATABASE CONNECTION & FALLBACK LOGIC
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SQLITE_DB_PATH = DATA_DIR / "ewb_command_center.db"

DATABASE_URL = os.getenv("DATABASE_URL")
_USE_POSTGRES = False

if DATABASE_URL and ("postgresql" in DATABASE_URL or "postgres" in DATABASE_URL):
    try:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        # Test PostgreSQL connection with a short timeout
        test_conn = psycopg2.connect(DATABASE_URL, connect_timeout=3)
        test_conn.close()
        _USE_POSTGRES = True
        print(f"[EWB Database] Connected successfully to PostgreSQL: {DATABASE_URL.split('@')[-1]}")
    except Exception as pg_err:
        print(f"[EWB Database] PostgreSQL unavailable ({pg_err}), falling back to SQLite: {SQLITE_DB_PATH}")
        _USE_POSTGRES = False
else:
    _USE_POSTGRES = False


class DBConnection:
    """Context manager for unified SQLite / PostgreSQL queries."""

    def __init__(self) -> None:
        self.use_postgres = _USE_POSTGRES
        self.conn = None

    def __enter__(self):
        if self.use_postgres:
            import psycopg2
            from psycopg2.extras import RealDictCursor

            self.conn = psycopg2.connect(DATABASE_URL)
            self.conn.autocommit = False
            return self
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(SQLITE_DB_PATH), timeout=10.0)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL;")
            self.conn.execute("PRAGMA foreign_keys=ON;")
            return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            if exc_type is None:
                self.conn.commit()
            else:
                self.conn.rollback()
            self.conn.close()

    def execute(self, query: str, params: tuple = ()) -> Any:
        if self.use_postgres:
            import psycopg2.extras

            cursor = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            pg_query = query.replace("?", "%s")
            cursor.execute(pg_query, params)
            return cursor
        else:
            return self.conn.execute(query, params)

    def fetchall(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        cursor = self.execute(query, params)
        rows = cursor.fetchall()
        if self.use_postgres:
            return [dict(r) for r in rows]
        else:
            return [dict(r) for r in rows]

    def fetchone(self, query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        cursor = self.execute(query, params)
        row = cursor.fetchone()
        if row is None:
            return None
        return dict(row)


def get_db() -> DBConnection:
    return DBConnection()


# =============================================================================
# SCHEMA INITIALIZATION & INITIAL SEEDING
# =============================================================================

def init_command_center_db() -> None:
    """Create all relational tables and seed baseline know-how standards and projects."""
    with get_db() as db:
        # 1. Projects Pipeline Table
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS ewb_projects (
                project_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                siruta INTEGER NOT NULL,
                uat_name TEXT NOT NULL,
                county TEXT NOT NULL,
                stage TEXT NOT NULL,
                intervention_type TEXT NOT NULL,
                priority_tier TEXT NOT NULL DEFAULT 'HIGH',
                project_lead TEXT NOT NULL,
                lead_phone TEXT,
                partner_entity TEXT,
                target_households INTEGER DEFAULT 0,
                target_pe INTEGER DEFAULT 0,
                target_students INTEGER DEFAULT 0,
                estimated_capex_eur REAL DEFAULT 0.0,
                csr_funded_eur REAL DEFAULT 0.0,
                grant_requested_eur REAL DEFAULT 0.0,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # 2. Grant Applications Table
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS ewb_grants (
                grant_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                programme_key TEXT NOT NULL,
                call_code TEXT NOT NULL,
                managing_authority TEXT NOT NULL,
                status TEXT NOT NULL,
                grant_amount_eur REAL NOT NULL,
                uat_cofinancing_eur REAL NOT NULL,
                csr_matching_eur REAL NOT NULL DEFAULT 0.0,
                etf_score REAL DEFAULT 85.0,
                submission_deadline TEXT,
                mysmis_code TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # 3. Know-How & Standards Articles Table
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS knowhow_articles (
                article_id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                normative_ref TEXT NOT NULL,
                summary TEXT NOT NULL,
                content_markdown TEXT NOT NULL,
                author TEXT NOT NULL,
                is_official INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            );
            """
        )

        # 4. Volunteer Field Notes & Lessons Learned Table
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS volunteer_field_notes (
                note_id TEXT PRIMARY KEY,
                article_id TEXT,
                project_id TEXT,
                author_name TEXT NOT NULL,
                qualification TEXT NOT NULL,
                county TEXT NOT NULL,
                title TEXT NOT NULL,
                note_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

    _seed_initial_data_if_empty()


def _seed_initial_data_if_empty() -> None:
    """Populate baseline know-how standards and projects if tables are empty."""
    with get_db() as db:
        existing_articles = db.fetchone("SELECT COUNT(*) as cnt FROM knowhow_articles")
        article_count = existing_articles["cnt"] if existing_articles else 0

        if article_count == 0:
            now_iso = datetime.now(timezone.utc).isoformat()
            from knowhow_seed import INITIAL_KNOWHOW_ARTICLES

            for a in INITIAL_KNOWHOW_ARTICLES:
                db.execute(
                    """
                    INSERT INTO knowhow_articles (
                        article_id, category, title, normative_ref, summary,
                        content_markdown, author, is_official, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        a["article_id"],
                        a["category"],
                        a["title"],
                        a["normative_ref"],
                        a["summary"],
                        a["content_markdown"],
                        a["author"],
                        1,
                        now_iso,
                    ),
                )

        existing_projects = db.fetchone("SELECT COUNT(*) as cnt FROM ewb_projects")
        proj_count = existing_projects["cnt"] if existing_projects else 0

        if proj_count == 0:
            now_iso = datetime.now(timezone.utc).isoformat()
            from knowhow_seed import INITIAL_EWB_PROJECTS, INITIAL_EWB_GRANTS

            for p in INITIAL_EWB_PROJECTS:
                db.execute(
                    """
                    INSERT INTO ewb_projects (
                        project_id, title, siruta, uat_name, county, stage,
                        intervention_type, priority_tier, project_lead, lead_phone,
                        partner_entity, target_households, target_pe, target_students,
                        estimated_capex_eur, csr_funded_eur, grant_requested_eur, notes,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p["project_id"],
                        p["title"],
                        p["siruta"],
                        p["uat_name"],
                        p["county"],
                        p["stage"],
                        p["intervention_type"],
                        p["priority_tier"],
                        p["project_lead"],
                        p["lead_phone"],
                        p["partner_entity"],
                        p["target_households"],
                        p["target_pe"],
                        p["target_students"],
                        p["estimated_capex_eur"],
                        p["csr_funded_eur"],
                        p["grant_requested_eur"],
                        p["notes"],
                        now_iso,
                        now_iso,
                    ),
                )

            for g in INITIAL_EWB_GRANTS:
                db.execute(
                    """
                    INSERT INTO ewb_grants (
                        grant_id, project_id, programme_key, call_code, managing_authority,
                        status, grant_amount_eur, uat_cofinancing_eur, csr_matching_eur,
                        etf_score, submission_deadline, mysmis_code, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        g["grant_id"],
                        g["project_id"],
                        g["programme_key"],
                        g["call_code"],
                        g["managing_authority"],
                        g["status"],
                        g["grant_amount_eur"],
                        g["uat_cofinancing_eur"],
                        g["csr_matching_eur"],
                        g["etf_score"],
                        g["submission_deadline"],
                        g["mysmis_code"],
                        now_iso,
                        now_iso,
                    ),
                )
