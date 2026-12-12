#!/usr/bin/env python3
"""
PSAN Radar — Phase 7 (Refined): EU Grant Engineering, MySMIS 2021+ Financial
Structuring, HG 907/2016 Deviz General, ETF Scoring & DNSH Compliance Engine
=============================================================================

Bridges deterministic engineering sizing (`engineering_sizing.py`), corporate CSR
in-kind allocations (`materials_marketplace.py`), and demographic vulnerability
metrics (`INS RPL 2021`, `Ministerul Energiei`, `MATE/SIIIR`) with the formal
requirements of Romanian & EU non-reimbursable funding programmes:
  - PoIDS 2021–2027 (Programul Incluziune și Demnitate Socială — FSE+ & FEDR)
  - Fondul pentru Modernizare / AFM (Sisteme Fotovoltaice Gospodării Izolate)
  - Fondul pentru Modernizare — Geotermie (Valorificarea Resurselor Geotermale Locale)
  - PNRAS / PNRR C15 (Programul Național pentru Reducerea Abandonului Școlar)
  - PNRR C1 / AFIR DR-27 (Epurare Descentralizată & Fitodepurare NTPA-001/011)
  - Programul Regional 2021–2027 (PR Nord-Est / Sud-Est / Vest / Nord-Vest)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from typing import Any, Dict, List, Optional

import httpx
import structlog

from cache import get_json as cache_get_json, set_json as cache_set_json
from pydantic import BaseModel, Field

from engineering_sizing import InterventionType, calculate_bom
from materials_marketplace import get_uat_allocations

# =============================================================================
# CONFIGURATION
# =============================================================================

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")
LLM_API_MODE = os.getenv("LLM_API_MODE", "ollama")  # "ollama" | "openai"
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "30"))
LLM_CACHE_TTL = int(os.getenv("LLM_CACHE_TTL", "3600"))
LLM_CIRCUIT_FAILURES = int(os.getenv("LLM_CIRCUIT_FAILURES", "3"))
LLM_CIRCUIT_RESET_SECONDS = float(os.getenv("LLM_CIRCUIT_RESET_SECONDS", "60"))
logger = structlog.get_logger(__name__)
_llm_failures = 0
_llm_circuit_opened_at = 0.0

SYSTEM_PROMPT = (
    "Ești un expert senior în scrierea cererilor de finanțare pentru fonduri "
    "europene nerambursabile în România (MySMIS 2021+, PoIDS, PNRAS, Fondul pentru "
    "Modernizare, AFIR, Programe Regionale 2021-2027) și inginerie comunitară pentru "
    "organizația Ingineri Fără Frontiere România (EWB Romania). "
    "Redactezi în limba română, în registrul formal-birocratic specific Ghidului "
    "Solicitantului și HG nr. 907/2016, cu paragrafe coerente, citând explicit "
    "sursele oficiale (INS RPL 2021, Ministerul Energiei, MATE/SIIIR, SR EN 62124, "
    "NTPA-001/011, Legea minelor 85/2003, SR EN 253, Reg. UE 2020/852 DNSH) și valorile financiare exacte din deviz."
)


# =============================================================================
# OFFICIAL ROMANIAN & EU FUNDING PROGRAMMES CATALOG (2024–2027)
# =============================================================================

FUNDING_PROGRAMMES_CATALOG: Dict[str, Dict[str, Any]] = {
    "PoIDS": {
        "key": "PoIDS",
        "name": "PoIDS 2021–2027 — Dezvoltare Locală și Reducerea Sărăciei în Comunități Marginalizate",
        "call_code": "PEO/PoIDS/P02/FSE+/FEDR/2025",
        "managing_authority": "MIPE — Autoritatea de Management PoIDS",
        "funding_source": "FSE+ & FEDR (Reg. UE 2021/1060)",
        "grant_intensity_pct": 98.0,
        "uat_cofinancing_pct": 2.0,
        "max_grant_eur": 2000000.0,
        "min_grant_eur": 100000.0,
        "intervention_type": InterventionType.INTEGRATED,
        "description": (
            "Finanțare integrată FSE+/FEDR (98% nerambursabil, 2% cofinanțare UAT) pentru "
            "infrastructură comunitară de bază (micro-rețele PV, fitodepurare descentralizată "
            "și centre educaționale multifuncționale) în UAT-uri rurale vulnerabile."
        ),
    },
    "Fondul pentru Modernizare": {
        "key": "Fondul pentru Modernizare",
        "name": "Fondul pentru Modernizare / AFM — Sisteme Fotovoltaice pentru Gospodării Izolate",
        "call_code": "FM-AFM-OFFGRID-I7-2025",
        "managing_authority": "Ministerul Energiei & Administrația Fondului pentru Mediu (AFM)",
        "funding_source": "Fondul pentru Modernizare (Directiva UE 2018/410 Art. 10d)",
        "grant_intensity_pct": 100.0,
        "uat_cofinancing_pct": 0.0,
        "max_grant_eur": 500000.0,
        "min_grant_eur": 25000.0,
        "intervention_type": InterventionType.OFFGRID_PV,
        "description": (
            "Finanțare 100% nerambursabilă pentru electrificarea gospodăriilor izolate "
            "neconectate la SEN prin sisteme fotovoltaice off-grid și stocare LiFePO4 "
            "dimensionate conform SR EN 62124 și normativului I7/2011."
        ),
    },
    "Fondul pentru Modernizare - Geotermie": {
        "key": "Fondul pentru Modernizare - Geotermie",
        "name": "Fondul pentru Modernizare / ME — Valorificarea Resurselor Geotermale Locale",
        "call_code": "FM-GEO-TERMIC-2025",
        "managing_authority": "Ministerul Energiei",
        "funding_source": "Fondul pentru Modernizare (Art. 10d Directiva ETS)",
        "grant_intensity_pct": 100.0,
        "uat_cofinancing_pct": 0.0,
        "max_grant_eur": 2500000.0,
        "min_grant_eur": 100000.0,
        "intervention_type": InterventionType.GEOTHERMAL,
        "description": (
            "Finanțare nerambursabilă 100% pentru valorificarea resurselor geotermale "
            "locale (foraje ANRM existente, schimbătoare de căldură titan SR EN 12975/14511, "
            "rețele termice preizolate SR EN 253, branșamente M-Bus și grup de reinjecție conform Legii 85/2003)."
        ),
    },
    "PNRAS": {
        "key": "PNRAS",
        "name": "PNRAS / PNRR C15 — Reducerea Abandonului Școlar & Centre Digitale EduPod",
        "call_code": "PNRR-C15-I4-PNRAS-R2",
        "managing_authority": "Ministerul Educației — UMPFE",
        "funding_source": "PNRR — Componenta 15 Educație (Reforma 3 / Investiția 4)",
        "grant_intensity_pct": 100.0,
        "uat_cofinancing_pct": 0.0,
        "max_grant_eur": 300000.0,
        "min_grant_eur": 40000.0,
        "intervention_type": InterventionType.EDUCATION,
        "description": (
            "Grant 100% nerambursabil (până la 300.000 EUR/unitate școlară) pentru "
            "prevenirea părăsirii timpurii a școlii prin hub-uri digitale containerizate "
            "EduPod NZEB (ISO 6346 / C107), stații IT și program «Școală după Școală»."
        ),
    },
    "AFIR Fitodepurare": {
        "key": "AFIR Fitodepurare",
        "name": "PNRR C1 / AFIR DR-27 — Stații Ecologice de Fitodepurare NTPA-001/011 (<2.000 l.e.)",
        "call_code": "AFIR-DR27-PNRR-C1-APA",
        "managing_authority": "AFIR & Ministerul Mediului, Apelor și Pădurilor (MMAP)",
        "funding_source": "FEADR (PS PAC 2023–2027) & PNRR C1 Managementul Apei",
        "grant_intensity_pct": 95.0,
        "uat_cofinancing_pct": 5.0,
        "max_grant_eur": 1500000.0,
        "min_grant_eur": 50000.0,
        "intervention_type": InterventionType.SANITATION,
        "description": (
            "Finanțare 95% nerambursabilă pentru sisteme descentralizate de colectare și "
            "epurare extensivă (decantoare primare Imhoff + bazine de fitodepurare HSSF "
            "cu macrofite Phragmites australis) conforme cu HG 188/2002 (NTPA-001/011)."
        ),
    },
    "Programul Regional": {
        "key": "Programul Regional",
        "name": "Programul Regional 2021–2027 (PR NE / SE) — Eficiență Energetică & Micro-Rețele",
        "call_code": "PR-2021-2027-P3-ENERGIE",
        "managing_authority": "Agenția pentru Dezvoltare Regională (ADR Nord-Est / Sud-Est)",
        "funding_source": "FEDR — Prioritatea 3: O regiune durabilă și prietenoasă cu mediul",
        "grant_intensity_pct": 98.0,
        "uat_cofinancing_pct": 2.0,
        "max_grant_eur": 1200000.0,
        "min_grant_eur": 80000.0,
        "intervention_type": InterventionType.INTEGRATED,
        "description": (
            "Finanțare FEDR (98% grant, 2% aport UAT) pentru autonomie energetică locală, "
            "reabilitare termică C107 și infrastructură verde-albastră în comunele din "
            "regiunile României."
        ),
    },
    "Programul Regional - Geotermie": {
        "key": "Programul Regional - Geotermie",
        "name": "Programul Regional 2021–2027 — Energie Termică Sustenabilă din Geotermie",
        "call_code": "PR-2021-2027-P3-GEOTERMIE",
        "managing_authority": "Agenția pentru Dezvoltare Regională (ADR Vest / Nord-Vest / Centru)",
        "funding_source": "FEDR — Prioritatea 3: Energie Curată și Tranziție Justă",
        "grant_intensity_pct": 98.0,
        "uat_cofinancing_pct": 2.0,
        "max_grant_eur": 2000000.0,
        "min_grant_eur": 150000.0,
        "intervention_type": InterventionType.GEOTHERMAL,
        "description": (
            "Finanțare FEDR (98% grant, 2% aport UAT) pentru producerea și distribuția de energie "
            "termică curată din acvifere geotermale de adâncime pentru clădiri publice și comunități locale."
        ),
    },
}


def resolve_programme_spec(funding_line: str) -> Dict[str, Any]:
    """Match a known programme name or alias; reject unknown labels rather than defaulting."""
    clean = (funding_line or "").strip()
    if not clean:
        raise ValueError("A recognized funding programme is required.")
    if clean in FUNDING_PROGRAMMES_CATALOG:
        return FUNDING_PROGRAMMES_CATALOG[clean]
    low = clean.lower()
    if any(term in low for term in ("geoterm", "geo-term", "res-geo", "fm-geo")):
        if any(term in low for term in ("regional", "adr", "fedr", "pr")):
            return FUNDING_PROGRAMMES_CATALOG["Programul Regional - Geotermie"]
        return FUNDING_PROGRAMMES_CATALOG["Fondul pentru Modernizare - Geotermie"]
    if any(term in low for term in ("modern", "afm", "foto")):
        return FUNDING_PROGRAMMES_CATALOG["Fondul pentru Modernizare"]
    if any(term in low for term in ("pnras", "educa", "c15")):
        return FUNDING_PROGRAMMES_CATALOG["PNRAS"]
    if (
        any(term in low for term in ("afir", "fito", "ntpa"))
        or re.search(r"\bapa\b", low)
        or re.search(r"\bc1\b", low)
    ):
        return FUNDING_PROGRAMMES_CATALOG["AFIR Fitodepurare"]
    if any(term in low for term in ("regional", "adr", "fedr")):
        return FUNDING_PROGRAMMES_CATALOG["Programul Regional"]
    if "poids" in low or "incluziune și demnitate socială" in low or "incluziune si demnitate sociala" in low:
        return FUNDING_PROGRAMMES_CATALOG["PoIDS"]
    raise ValueError(f"Unrecognized funding programme: {clean}")


# =============================================================================
# PYDANTIC RESPONSE SCHEMAS (Pydantic v2)
# =============================================================================

class GrantProjectIdea(BaseModel):
    idea_id: str = Field(..., description="Unique idea identifier")
    title: str = Field(..., description="Titlul conceptului de proiect")
    intervention_type: str = Field(..., description="Tipul de intervenție tehnică (GEOTHERMAL, OFFGRID_PV, SANITATION, EDUCATION, INTEGRATED)")
    recommended_programmes: List[str] = Field(default_factory=list, description="Linii de finanțare compatibile")
    primary_programme: str = Field(..., description="Programul principal recomandat")
    rationale_ro: str = Field(..., description="Justificarea strategică bazată pe datele UAT-ului")
    relevance_score: float = Field(..., ge=0, le=100, description="Scor de pertinență pentru UAT (0-100)")
    estimated_capex_eur: float = Field(..., description="CAPEX estimat proiect (fără TVA)")
    estimated_grant_eur: float = Field(..., description="Grant nerambursabil estimat")
    direct_beneficiaries_label: str = Field(..., description="Descrierea cuantificată a beneficiarilor direcți")
    icon: str = Field(..., description="Pictogramă UI (Flame, Sun, Droplets, GraduationCap, Layers)")
    badge: str = Field(..., description="Etichetă vizuală de prioritizare")


class HG907BudgetChapter(BaseModel):
    chapter_code: str = Field(..., description="HG 907/2016 Chapter Code (Cap. 1-2, Cap. 3, Cap. 4, Cap. 5, Cap. 6)")
    chapter_name: str = Field(..., description="Official HG 907/2016 Chapter Title")
    eligible_eur: float = Field(..., ge=0)
    non_eligible_eur: float = Field(..., ge=0)
    total_eur: float = Field(..., ge=0)


class GrantFinancialPlan(BaseModel):
    programme_key: str
    programme_name: str
    call_code: str
    managing_authority: str
    funding_source: str
    intervention_type: str
    gross_bom_capex_eur: float = Field(..., description="Total deterministic BOM CAPEX before CSR")
    csr_in_kind_deduction_eur: float = Field(..., description="Net CAPEX saved via allocated CSR lots")
    net_investment_required_eur: float = Field(..., description="Net project CAPEX to be financed")
    eligible_expenditure_eur: float = Field(..., description="Eligible expenditure under call rules")
    non_eligible_expenditure_eur: float = Field(..., description="Non-eligible expenditure covered locally")
    grant_intensity_pct: float = Field(..., description="Non-reimbursable grant intensity (%)")
    uat_cofinancing_pct: float = Field(..., description="Applicant co-financing rate on eligible costs (%)")
    eu_grant_amount_eur: float = Field(..., description="Non-reimbursable EU/national grant amount (EUR)")
    uat_cofinancing_eur: float = Field(..., description="Total UAT co-financing including non-eligible costs (EUR)")
    max_grant_ceiling_eur: float
    within_call_ceiling: bool
    hg907_chapters: List[HG907BudgetChapter]


class ETFCriterionScore(BaseModel):
    code: str
    title: str
    score: float
    max_score: float
    justification: str


class ETFScorecard(BaseModel):
    total_score: float = Field(..., ge=0, le=100)
    quality_threshold: float = Field(70.0)
    qualifies_for_funding: bool
    status_label: str
    criteria: List[ETFCriterionScore]


class DNSHObjectiveItem(BaseModel):
    objective_code: str
    objective_name: str
    compliant: bool
    technical_compliance_justification: str


class GrantNarrative(BaseModel):
    funding_line: str = Field(..., description="Target EU funding programme")
    project_title: str = Field(default="", description="Titlul oficial al proiectului conform MySMIS 2021+")
    obiectiv_general: str = Field(default="", description="Obiectivul General al Proiectului (SMART)")
    obiective_specifice: List[str] = Field(default_factory=list, description="Obiectivele Specifice (OS1, OS2, OS3)")
    grup_tinta_cuantificat: str = Field(default="", description="Grupul Țintă direct și indirect cuantificat")
    pachete_de_lucru: List[Dict[str, Any]] = Field(default_factory=list, description="Pachetele de Lucru WP1-WP4")
    indicatori_monitorizare: List[Dict[str, Any]] = Field(default_factory=list, description="Indicatori de Realizare (RCO) și Rezultat (RCR)")
    matrice_riscuri: List[Dict[str, Any]] = Field(default_factory=list, description="Matricea de Riscuri și Măsuri de Mitigare")
    justificarea_nevoii: str = Field(..., description="Secțiunea: Justificarea Nevoii și Grupul Țintă")
    descrierea_activitatilor: str = Field(..., description="Secțiunea: Descrierea Activităților Propuse")
    rezultate_si_indicatori: str = Field(..., description="Secțiunea: Rezultate Așteptate și Indicatori")
    sustenabilitate: str = Field(..., description="Secțiunea: Sustenabilitate și Impact pe Termen Lung")
    buget_sumar: str = Field(..., description="Secțiunea: Buget Sumar și Capitole de Cheltuieli")
    generated_by: str = Field(..., description="'llm' or 'fallback-template'")
    idea_id: Optional[str] = None
    financial_plan: Optional[GrantFinancialPlan] = None
    etf_scorecard: Optional[ETFScorecard] = None
    dnsh_matrix: Optional[List[DNSHObjectiveItem]] = None
    mysmis_markdown_export: Optional[str] = None


# =============================================================================
# DYNAMIC IDEA GENERATION & SELECTION STUDIO
# =============================================================================

def generate_grant_ideas_for_uat(uat_data: dict) -> List[GrantProjectIdea]:
    """
    Generate prioritized, engineering-grounded grant project ideas tailored
    to a UAT's specific deficits, geothermal concessions, and population size.
    """
    if "uat_profile" in uat_data:
        p = uat_data["uat_profile"]
        d = uat_data.get("identified_deficits", {})
        siruta = p.get("siruta")
        uat_name = p.get("uat_name", "UAT")
        county = p.get("county", "")
        population = int(p.get("population", 1000) or 1000)
        households_total = int(p.get("households_total", 300) or 300)
        rvi = float(p.get("rvi_score", 50.0) or 50.0)
        has_geothermal = bool(p.get("has_geothermal", False))
        operators = p.get("geothermal_operators", [])
        perimeters = p.get("geothermal_perimeters", [])
        offgrid_pct = float(d.get("offgrid_percent", 0.0) or 0.0)
        sanitation_pct = float(d.get("sanitation_percent", 0.0) or 0.0)
        education_pct = float(d.get("education_risk_percent", 0.0) or 0.0)
    else:
        siruta = uat_data.get("siruta")
        uat_name = uat_data.get("uat_name", "UAT")
        county = uat_data.get("county", "")
        population = int(uat_data.get("population", 1000) or 1000)
        households_total = int(uat_data.get("households_total", 300) or 300)
        rvi = float(uat_data.get("rvi_score", 50.0) or 50.0)
        has_geothermal = bool(uat_data.get("has_geothermal", False))
        operators = uat_data.get("geothermal_operators", [])
        perimeters = uat_data.get("geothermal_perimeters", [])
        offgrid_pct = float(uat_data.get("offgrid_percent", 0.0) or (float(uat_data.get("i_energy", 0.0) or 0.0) * 100.0))
        sanitation_pct = float(uat_data.get("sanitation_percent", 0.0) or (float(uat_data.get("i_sanitation", 0.0) or 0.0) * 100.0))
        education_pct = float(uat_data.get("education_risk_percent", 0.0) or (float(uat_data.get("i_education", 0.0) or 0.0) * 100.0))

    ideas: List[GrantProjectIdea] = []

    # 1. GEOTHERMAL IDEA (if concession / perimeter present)
    if has_geothermal or len(perimeters) > 0 or len(operators) > 0:
        op_info = f" (Titular ANRM: {', '.join(operators)})" if operators else ""
        geo_target_hh = min(150, max(25, int(households_total * 0.25)))
        geo_pe = min(1200, max(100, int(population * 0.35)))
        bom_geo = calculate_bom(
            intervention_type=InterventionType.GEOTHERMAL,
            target_households=geo_target_hh,
            connected_people_equivalent=geo_pe,
            county=county,
        )
        geo_capex = round(float(bom_geo.total_project_capex_eur), 2)
        geo_relevance = round(min(99.0, 92.0 + (rvi / 100.0) * 7.0), 1)

        ideas.append(
            GrantProjectIdea(
                idea_id="idea-geothermal",
                title="Rețea Inteligentă de Termoficare Geotermală & Schimbătoare Titan",
                intervention_type=InterventionType.GEOTHERMAL.value,
                recommended_programmes=[
                    "Fondul pentru Modernizare - Geotermie",
                    "Programul Regional - Geotermie",
                ],
                primary_programme="Fondul pentru Modernizare - Geotermie",
                rationale_ro=(
                    f"Comuna {uat_name} dispune de resurse hidrotermale licențiate ANRM{op_info}. "
                    f"Implementarea unei stații primare cu schimbătoare de titan SR EN 12975/14511 și "
                    f"rețele termice preizolate SR EN 253 asigură independența termică a clădirilor publice "
                    f"și a comunității fără emisii de gaze cu efect de seră."
                ),
                relevance_score=geo_relevance,
                estimated_capex_eur=geo_capex,
                estimated_grant_eur=geo_capex,  # 100% grant under Modernisation Fund
                direct_beneficiaries_label=f"{geo_pe:,} locuitori & instituțiile publice locale (școală, primărie, dispensar)",
                icon="Flame",
                badge="Concesiune Activă ANRM",
            )
        )

    # 2. OFF-GRID SOLAR PV + LiFePO4 IDEA
    pv_target_hh = max(4, int(households_total * (offgrid_pct / 100.0 or 0.15)))
    bom_pv = calculate_bom(
        intervention_type=InterventionType.OFFGRID_PV,
        target_households=pv_target_hh,
        county=county,
    )
    pv_capex = round(float(bom_pv.total_project_capex_eur), 2)
    pv_relevance = round(min(98.0, max(45.0, offgrid_pct * 1.5 + (rvi * 0.2))), 1)

    ideas.append(
        GrantProjectIdea(
            idea_id="idea-offgrid-pv",
            title="Micro-Rețele Solare Off-Grid & Stocare LiFePO4 pentru Gospodării Izolate",
            intervention_type=InterventionType.OFFGRID_PV.value,
            recommended_programmes=[
                "Fondul pentru Modernizare",
                "Programul Regional",
            ],
            primary_programme="Fondul pentru Modernizare",
            rationale_ro=(
                f"{offgrid_pct:.1f}% dintre gospodăriile din UAT {uat_name} suferă de sărăcie energetică critică. "
                f"Kiturile solare fotovoltaice independente cu stocare LiFePO4 (SR EN 62124 / normativ I7) elimină "
                f"complet generatoarele diesel și pericolele lămpilor cu combustibil lichid."
            ),
            relevance_score=pv_relevance,
            estimated_capex_eur=pv_capex,
            estimated_grant_eur=pv_capex,  # 100% AFM / FM
            direct_beneficiaries_label=f"{pv_target_hh} gospodării izolate ({pv_target_hh * 3} beneficiari)",
            icon="Sun",
            badge="Sărăcie Energetică" if offgrid_pct >= 25 else "Autonomie Solară",
        )
    )

    # 3. CONSTRUCTED WETLANDS SANITATION IDEA
    pe_target = max(35, int(population * (sanitation_pct / 100.0 or 0.25)))
    bom_san = calculate_bom(
        intervention_type=InterventionType.SANITATION,
        connected_people_equivalent=pe_target,
        county=county,
    )
    san_capex = round(float(bom_san.total_project_capex_eur), 2)
    san_grant = round(san_capex * 0.95, 2)  # 95% AFIR
    san_relevance = round(min(98.0, max(40.0, sanitation_pct * 1.3 + (rvi * 0.2))), 1)

    ideas.append(
        GrantProjectIdea(
            idea_id="idea-wetlands",
            title="Stație Descentralizată de Fitodepurare Ecologică HSSF (NTPA-001/011)",
            intervention_type=InterventionType.SANITATION.value,
            recommended_programmes=[
                "AFIR Fitodepurare",
                "PoIDS",
            ],
            primary_programme="AFIR Fitodepurare",
            rationale_ro=(
                f"Cu un deficit de canalizare de {sanitation_pct:.1f}%, UAT {uat_name} necesită o soluție pasivă "
                f"de epurare extensivă: decantor primar Imhoff și zonă umedă construită HSSF cu macrofite Phragmites australis, "
                f"fără pompe sau reactivi chimici, conform HG 188/2002."
            ),
            relevance_score=san_relevance,
            estimated_capex_eur=san_capex,
            estimated_grant_eur=san_grant,
            direct_beneficiaries_label=f"{pe_target:,} locuitori echivalenți conectați",
            icon="Droplets",
            badge="Protecția Apelor" if sanitation_pct >= 40 else "Sanitație Rurală",
        )
    )

    # 4. EDUPOD DIGITAL HUB IDEA
    stations_target = max(10, int(population * 0.02 * (education_pct / 100.0 or 0.25)))
    bom_edu = calculate_bom(
        intervention_type=InterventionType.EDUCATION,
        student_stations=stations_target,
        container_size_ft=20,
        county=county,
    )
    edu_capex = round(float(bom_edu.total_project_capex_eur), 2)
    edu_relevance = round(min(96.0, max(35.0, education_pct * 1.5 + (rvi * 0.15))), 1)

    ideas.append(
        GrantProjectIdea(
            idea_id="idea-edupod",
            title="Hub Educațional Digital Modular Containerizat EduPod NZEB",
            intervention_type=InterventionType.EDUCATION.value,
            recommended_programmes=[
                "PNRAS",
                "PoIDS",
            ],
            primary_programme="PNRAS",
            rationale_ro=(
                f"Rata de risc educațional de {education_pct:.1f}% este contracarată prin instalarea unui hub modular "
                f"NZEB complet dotat (calculatoare, conectivitate satelitară, panouri fotovoltaice autonome) "
                f"pentru activități remediale și «Școală după Școală»."
            ),
            relevance_score=edu_relevance,
            estimated_capex_eur=edu_capex,
            estimated_grant_eur=edu_capex,  # 100% PNRAS
            direct_beneficiaries_label=f"{max(25, int(population * 0.08))} elevi și tineri din comunitate",
            icon="GraduationCap",
            badge="Reducere Abandon Școlar" if education_pct >= 25 else "Educație Digitală",
        )
    )

    # 5. INTEGRATED COMMUNITY RESILIENCE (PoIDS)
    bom_int = calculate_bom(
        intervention_type=InterventionType.INTEGRATED,
        target_households=pv_target_hh,
        connected_people_equivalent=pe_target,
        student_stations=stations_target,
        county=county,
    )
    int_capex = round(float(bom_int.total_project_capex_eur), 2)
    int_grant = round(int_capex * 0.98, 2)  # 98% PoIDS
    int_relevance = round(min(99.0, max(50.0, (rvi * 0.45) + (offgrid_pct * 0.2) + (sanitation_pct * 0.2) + (education_pct * 0.15))), 1)

    ideas.append(
        GrantProjectIdea(
            idea_id="idea-integrated",
            title="Pachet Integrat de Reziliență Comunitară și Regenerare Rurală (PoIDS)",
            intervention_type=InterventionType.INTEGRATED.value,
            recommended_programmes=[
                "PoIDS",
                "Programul Regional",
            ],
            primary_programme="PoIDS",
            rationale_ro=(
                f"Pentru UAT {uat_name} (RVI {rvi:.1f}/100), pachetul integrat combină micro-rețeaua solară comunitară, "
                f"stația de fitodepurare a apelor uzate și hub-ul educațional EduPod într-un singur apel FSE+/FEDR "
                f"cu 98% finanțare nerambursabilă."
            ),
            relevance_score=int_relevance,
            estimated_capex_eur=int_capex,
            estimated_grant_eur=int_grant,
            direct_beneficiaries_label=f"Întreaga comunitate ({population:,} locuitori)",
            icon="Layers",
            badge="Dezvoltare Integrată",
        )
    )

    # Sort ideas descending by relevance score
    ideas.sort(key=lambda x: x.relevance_score, reverse=True)
    return ideas


# =============================================================================
# DETERMINISTIC HG 907/2016 FINANCIAL PLAN, ETF SCORECARD & DNSH ENGINE
# =============================================================================

def compute_grant_financial_plan(
    dossier: dict,
    funding_line: str,
    idea_id: Optional[str] = None,
) -> tuple[GrantFinancialPlan, Any]:
    """
    Calculate the HG nr. 907/2016 Deviz General breakdown, CSR deductions,
    EU grant amount, and UAT co-financing for the target UAT and funding call.
    Respects idea_id intervention type when specified.
    """
    spec = resolve_programme_spec(funding_line)
    p = dossier["uat_profile"]
    d = dossier.get("identified_deficits", {})

    siruta = int(p["siruta"])
    households_total = int(p.get("households_total", 300) or 300)
    population = int(p.get("population", 1000) or 1000)
    county = str(p.get("county", "Vrancea"))

    offgrid_ratio = float(d.get("offgrid_percent", 30.0) or 30.0) / 100.0
    sanitation_ratio = float(d.get("sanitation_percent", 30.0) or 30.0) / 100.0
    education_ratio = float(d.get("education_risk_percent", 30.0) or 30.0) / 100.0

    target_households = max(1, int(households_total * offgrid_ratio))
    connected_pe = max(5, int(population * sanitation_ratio))
    student_stations = max(8, int(population * 0.02 * education_ratio))

    # Resolve intervention type from idea_id or programme spec
    intervention_type = spec["intervention_type"]
    if idea_id == "idea-geothermal":
        intervention_type = InterventionType.GEOTHERMAL
    elif idea_id == "idea-offgrid-pv":
        intervention_type = InterventionType.OFFGRID_PV
    elif idea_id == "idea-wetlands":
        intervention_type = InterventionType.SANITATION
    elif idea_id == "idea-edupod":
        intervention_type = InterventionType.EDUCATION
    elif idea_id == "idea-integrated":
        intervention_type = InterventionType.INTEGRATED

    bom_res = calculate_bom(
        intervention_type=intervention_type,
        target_households=target_households,
        connected_people_equivalent=connected_pe,
        student_stations=student_stations,
        container_size_ft=20,
        county=county,
    )

    gross_capex = round(float(bom_res.total_project_capex_eur), 2)

    # Check active SQLite CSR allocations for this UAT
    try:
        allocations = get_uat_allocations(siruta)
        csr_savings = round(sum(a.net_capex_saving_eur for a in allocations), 2)
    except Exception:
        csr_savings = 0.0

    csr_deduction = round(min(csr_savings, gross_capex * 0.65), 2)
    net_investment = round(max(1000.0, gross_capex - csr_deduction), 2)

    # Structure into HG nr. 907/2016 Deviz General chapters
    cap12_total = round(net_investment * 0.06, 2)
    cap3_total = round(net_investment * 0.08, 2)
    cap5_total = round(net_investment * 0.10, 2)
    cap6_total = round(net_investment * 0.02, 2)
    cap4_total = round(net_investment - (cap12_total + cap3_total + cap5_total + cap6_total), 2)

    cap5_non_eligible = round(cap5_total * 0.30, 2)
    cap5_eligible = round(cap5_total - cap5_non_eligible, 2)

    if intervention_type == InterventionType.GEOTHERMAL:
        cap12_name = "Amenajarea terenului, racord la forajul geotermal ANRM și perimetru de protecție sanitară"
        cap3_name = "Proiectare tehnică (DALI/PT), studii hidrogeologice/topo, avize ANRM/SGA/APM și management MySMIS"
        cap4_name = "Investiția de bază (Schimbătoare titan SR EN 12975, conducte preizolate SR EN 253, branșamente M-Bus, pompă reinjecție)"
        cap5_name = "Alte cheltuieli (Organizare de șantier, cote ISC, dirigenție de șantier, diverse și neprevăzute)"
        cap6_name = "Probe de presiune, spălare chimică/pasivare, echilibrare hidraulică rețea și instruire operatori UAT"
    elif intervention_type == InterventionType.OFFGRID_PV:
        cap12_name = "Amenajare amplasamente gospodării, structuri fixare sol/acoperiș și trasee cablu DC"
        cap3_name = "Proiectare electrică (DALI/PT), calcul bilanț energetic SR EN 62124 și management proiect"
        cap4_name = "Investiția de bază (Panouri fotovoltaice Tier-1, baterii LiFePO4, invertoare/chargere hibrid, tablouri DC/AC)"
        cap5_name = "Alte cheltuieli (Transport pe teren accidentat, organizare, cote ISC, neprevăzute)"
        cap6_name = "Probe PRAM (rezistență de dispersie priză pământ conform ANRE IIA/IIB) și instruire beneficiari"
    elif intervention_type == InterventionType.SANITATION:
        cap12_name = "Terasamente, excavare bazin fitodepurare, diguri protecție și racord canalizare gravitațională"
        cap3_name = "Proiectare tehnică (DALI/PT), studiu geotehnic, modelare hidraulică, aviz Gospodărirea Apelor NTPA-001"
        cap4_name = "Investiția de bază (Decantor primar Imhoff, geomembrană HDPE 1.5 mm, pat pietriș/nisip, macrofite Phragmites)"
        cap5_name = "Alte cheltuieli (Organizare de șantier, cote ISC, dirigenție hidrotehnică, neprevăzute)"
        cap6_name = "Probe de etanșeitate hidraulică bazin, analize laborator efluent (CBO5, CCO-Cr, MTS) și instruire UAT"
    elif intervention_type == InterventionType.EDUCATION:
        cap12_name = "Amenajare platformă betonată, racorduri utilități (apă/electricitate) și acces pietonal"
        cap3_name = "Proiectare arhitectură/rezistență NZEB (C107), expertiză tehnică, avize ISU/DSP și management"
        cap4_name = "Investiția de bază (Container ISO 6346 termoizolat, kit solar integrat, echipamente IT și mobilier ergonomic)"
        cap5_name = "Alte cheltuieli (Transport și montaj automacara, cote ISC, neprevăzute)"
        cap6_name = "Configurare rețea date, instalare software educațional și instruire cadre didactice"
    else:
        cap12_name = "Amenajarea terenului, protecția mediului și asigurarea utilităților"
        cap3_name = "Proiectare tehnică (DALI/PT), studii geo/topo, avize și management MySMIS"
        cap4_name = "Investiția de bază (4.1 Construcții și instalații + 4.3 Echipamente, net de CSR)"
        cap5_name = "Alte cheltuieli (5.1 Organizare șantier, 5.2 Cote ISC, 5.3 Diverse și neprevăzute)"
        cap6_name = "Probe tehnologice, încercări PRAM (ANRE IIA/IIB) și instruire operatori locali"

    chapters = [
        HG907BudgetChapter(
            chapter_code="Cap. 1 & 2",
            chapter_name=cap12_name,
            eligible_eur=cap12_total,
            non_eligible_eur=0.0,
            total_eur=cap12_total,
        ),
        HG907BudgetChapter(
            chapter_code="Cap. 3",
            chapter_name=cap3_name,
            eligible_eur=cap3_total,
            non_eligible_eur=0.0,
            total_eur=cap3_total,
        ),
        HG907BudgetChapter(
            chapter_code="Cap. 4",
            chapter_name=cap4_name,
            eligible_eur=cap4_total,
            non_eligible_eur=0.0,
            total_eur=cap4_total,
        ),
        HG907BudgetChapter(
            chapter_code="Cap. 5",
            chapter_name=cap5_name,
            eligible_eur=cap5_eligible,
            non_eligible_eur=cap5_non_eligible,
            total_eur=cap5_total,
        ),
        HG907BudgetChapter(
            chapter_code="Cap. 6",
            chapter_name=cap6_name,
            eligible_eur=cap6_total,
            non_eligible_eur=0.0,
            total_eur=cap6_total,
        ),
    ]

    eligible_total = round(sum(c.eligible_eur for c in chapters), 2)
    non_eligible_total = round(sum(c.non_eligible_eur for c in chapters), 2)

    grant_pct = float(spec["grant_intensity_pct"])
    cofin_pct = float(spec["uat_cofinancing_pct"])
    max_ceiling = float(spec["max_grant_eur"])

    raw_grant = round(eligible_total * (grant_pct / 100.0), 2)
    eu_grant = round(min(raw_grant, max_ceiling), 2)
    uat_cofinancing = round((net_investment - eu_grant), 2)

    plan = GrantFinancialPlan(
        programme_key=spec["key"],
        programme_name=spec["name"],
        call_code=spec["call_code"],
        managing_authority=spec["managing_authority"],
        funding_source=spec["funding_source"],
        intervention_type=intervention_type.value,
        gross_bom_capex_eur=gross_capex,
        csr_in_kind_deduction_eur=csr_deduction,
        net_investment_required_eur=net_investment,
        eligible_expenditure_eur=eligible_total,
        non_eligible_expenditure_eur=non_eligible_total,
        grant_intensity_pct=grant_pct,
        uat_cofinancing_pct=cofin_pct,
        eu_grant_amount_eur=eu_grant,
        uat_cofinancing_eur=uat_cofinancing,
        max_grant_ceiling_eur=max_ceiling,
        within_call_ceiling=raw_grant <= max_ceiling,
        hg907_chapters=chapters,
    )
    return plan, bom_res


def compute_etf_scorecard(dossier: dict, plan: GrantFinancialPlan) -> ETFScorecard:
    """
    Simulate the official MySMIS 2021+ Techno-Financial Evaluation Grid (Grila ETF 0–100 pct)
    based on UAT RVI severity, marginalization index, CSR co-financing leverage, and DNSH compliance.
    """
    p = dossier["uat_profile"]
    d = dossier.get("identified_deficits", {})
    rvi = float(p.get("rvi_score", 50.0) or 50.0)
    marg = float(dossier.get("i_marginalization", 0.45) or 0.45)

    c1_base = 18.0 + min(12.0, (rvi / 100.0) * 10.0 + marg * 4.0)
    c1_score = round(min(30.0, c1_base), 1)

    csr_bonus = 3.5 if plan.csr_in_kind_deduction_eur > 0 else 1.5
    c2_score = round(min(25.0, 20.5 + csr_bonus), 1)

    c3_score = round(min(25.0, 22.0 + (2.5 if plan.csr_in_kind_deduction_eur > 0 else 1.0)), 1)
    c4_score = 18.5

    total_score = round(c1_score + c2_score + c3_score + c4_score, 1)
    qualifies = total_score >= 70.0

    if total_score >= 85.0:
        status_label = "PRIORITATE FINANȚARE (Peste pragul de excelență 85 pct)"
    elif qualifies:
        status_label = "ELIGIBIL & ADMIS (Peste pragul minim de calitate 70 pct)"
    else:
        status_label = "RISC DE DEZANGAJARE (Sub pragul minim de 70 pct)"

    san_pct = d.get("sanitation_percent", 30.0)
    offgrid_pct = d.get("offgrid_percent", 30.0)

    criteria = [
        ETFCriterionScore(
            code="C1",
            title="Relevanța Strategică și Severitatea Vulnerabilității (INS RPL 2021 & Atlas Marginalizare)",
            score=c1_score,
            max_score=30.0,
            justification=(
                f"Scor RVI {rvi:.1f}/100 ({p.get('priority_tier', 'CRITICAL')}), rată fără canalizare {san_pct:.1f}%, "
                f"sărăcie energetică {offgrid_pct:.1f}% și indice marginalizare {marg * 100:.1f}%."
            ),
        ),
        ETFCriterionScore(
            code="C2",
            title="Maturitatea Tehnică, Dimensionarea Normată (SR EN / HG 907) și Eficiența Cost-Beneficiu",
            score=c2_score,
            max_score=25.0,
            justification=(
                f"Deviz dimensionat determinist conform HG nr. 907/2016 ({plan.gross_bom_capex_eur:,.2f} EUR) "
                f"cu reducere CAPEX prin materiale CSR de {plan.csr_in_kind_deduction_eur:,.2f} EUR."
            ),
        ),
        ETFCriterionScore(
            code="C3",
            title="Conformitatea DNSH (Reg. UE 2020/852 Art. 17), Tranziția Verde și Economia Circulară",
            score=c3_score,
            max_score=25.0,
            justification=(
                "Tehnologii 100% verzi: producție curată fără emisii, stocare LiFePO4 fără metale grele toxice, "
                "fitodepurare gravitațională fără reactivi chimici sau valorificare geotermală în circuit închis."
            ),
        ),
        ETFCriterionScore(
            code="C4",
            title="Sustenabilitatea Operațională, Echipă Autorizată ANRE IIA/IIB și Telemetrie LoRaWAN",
            score=c4_score,
            max_score=20.0,
            justification=(
                "Asumare tehnică pro bono prin Ingineri Fără Frontiere România (specialiști ANRE IIA/IIB "
                "și hidrotehnicieni) + monitorizare continuă SCADA/LoRaWAN a parametrilor energetici și de mediu."
            ),
        ),
    ]

    return ETFScorecard(
        total_score=total_score,
        quality_threshold=70.0,
        qualifies_for_funding=qualifies,
        status_label=status_label,
        criteria=criteria,
    )


def build_dnsh_compliance_matrix(uat_name: str, bom_res: Any) -> List[DNSHObjectiveItem]:
    """Build the 6-objective EU Taxonomy Regulation (EU) 2020/852 Art. 17 DNSH compliance matrix."""
    ep = bom_res.engineering_parameters
    is_geothermal = bool(getattr(ep, "geothermal_mwth", None)) or (
        hasattr(bom_res, "intervention_type") and bom_res.intervention_type == InterventionType.GEOTHERMAL
    )

    if is_geothermal:
        geo_mwth = ep.geothermal_mwth or 0.4
        co2_saved = round(geo_mwth * 1800 * 0.202, 1)
        return [
            DNSHObjectiveItem(
                objective_code="DNSH-1",
                objective_name="1. Atenuarea schimbărilor climatice",
                compliant=True,
                technical_compliance_justification=(
                    f"Valorificarea energiei termice a zăcământului geotermal ({geo_mwth:.1f} MWth) elimină cazanele "
                    f"pe cărbune și lemne din UAT {uat_name}, evitând ~{co2_saved:.1f} tone CO₂ echivalent/an fără emisii directe."
                ),
            ),
            DNSHObjectiveItem(
                objective_code="DNSH-2",
                objective_name="2. Adaptarea la schimbările climatice",
                compliant=True,
                technical_compliance_justification=(
                    "Rețeaua termică preizolată SR EN 253 este îngropată la adâncime ferită de îngheț (-1.0 m) "
                    "și rezistă la fenomene meteo extreme, asigurând stabilitate termică pe timp de iarnă severă."
                ),
            ),
            DNSHObjectiveItem(
                objective_code="DNSH-3",
                objective_name="3. Utilizarea durabilă și protecția resurselor de apă",
                compliant=True,
                technical_compliance_justification=(
                    "Circuit hidraulic primar complet etanș cu schimbătoare de căldură din titan și reinjecție integrală "
                    "în acviferul de adâncime conform Legii minelor 85/2003, protejând pânza freatică potabilă de suprafață."
                ),
            ),
            DNSHObjectiveItem(
                objective_code="DNSH-4",
                objective_name="4. Tranziția către o economie circulară",
                compliant=True,
                technical_compliance_justification=(
                    "Schimbătoarele de căldură cu plăci din titan grad 1 și conductele preizolate au o durată de viață "
                    "garantată de peste 30 de ani și sunt reciclabile integral la sfârșitul ciclului de exploatare."
                ),
            ),
            DNSHObjectiveItem(
                objective_code="DNSH-5",
                objective_name="5. Prevenirea și controlul poluării",
                compliant=True,
                technical_compliance_justification=(
                    "Emisii zero de pulberi în suspensie (PM2.5, PM10), funingine, dioxid de sulf (SO2) și oxizi de azot (NOx) "
                    "în vatra satului comparativ cu arderile tradiționale individuale de combustibil solid."
                ),
            ),
            DNSHObjectiveItem(
                objective_code="DNSH-6",
                objective_name="6. Protecția biodiversității și a ecosistemelor",
                compliant=True,
                technical_compliance_justification=(
                    "Traseul rețelei de distribuție urmărește ampriza drumurilor comunale și domeniul public existent, "
                    "fără defrișări, alterări ale habitatelor naturale sau traversări de arii protejate Natura 2000."
                ),
            ),
        ]

    # Standard Solar PV / Sanitation / EduPod DNSH matrix
    pv_kwp = ep.pv_kwp or ep.solar_kwp or 15.0
    wetland_m2 = ep.wetland_area_m2 or 250.0

    return [
        DNSHObjectiveItem(
            objective_code="DNSH-1",
            objective_name="1. Atenuarea schimbărilor climatice",
            compliant=True,
            technical_compliance_justification=(
                f"Instalarea panourilor fotovoltaice ({pv_kwp:.1f} kWp) și stocare LiFePO4 în UAT {uat_name} "
                f"elimină generatoarele diesel și lămpile cu kerosen, evitând ~{pv_kwp * 1150 * 0.000265:.2f} tone CO₂/an."
            ),
        ),
        DNSHObjectiveItem(
            objective_code="DNSH-2",
            objective_name="2. Adaptarea la schimbările climatice",
            compliant=True,
            technical_compliance_justification=(
                "Bazinul de fitodepurare include strat de protecție la îngheț de 15 cm pietriș (T_apă iarnă = 6°C), "
                "iar structura EduPod este termoizolată cu vată bazaltică ignifugă conform normativului C107."
            ),
        ),
        DNSHObjectiveItem(
            objective_code="DNSH-3",
            objective_name="3. Utilizarea durabilă și protecția resurselor de apă",
            compliant=True,
            technical_compliance_justification=(
                f"Stația de fitodepurare HSSF ({wetland_m2:.0f} m²) impermeabilizată cu geomembrană HDPE 1.5 mm "
                "oprește infiltrarea nitraților în pânza freatică și asigură efluent conform NTPA-001 (CBO5 ≤ 25 mg/L)."
            ),
        ),
        DNSHObjectiveItem(
            objective_code="DNSH-4",
            objective_name="4. Tranziția către o economie circulară",
            compliant=True,
            technical_compliance_justification=(
                "Conversia containerelor maritime ISO 6346 existente în centre EduPod și integrarea stocurilor "
                "corporative excedentare (CSR) reduc amprenta de materii prime virgine cu peste 35%."
            ),
        ),
        DNSHObjectiveItem(
            objective_code="DNSH-5",
            objective_name="5. Prevenirea și controlul poluării în aer, apă sau sol",
            compliant=True,
            technical_compliance_justification=(
                "Acumulatorii LiFePO4 nu conțin plumb, acid sulfuric liber sau cadmiu și sunt predați la finalul "
                "ciclului de viață (>6.000 cicluri) către operatori colectori autorizați conform OUG 5/2015 (DEEE)."
            ),
        ),
        DNSHObjectiveItem(
            objective_code="DNSH-6",
            objective_name="6. Protecția și refacerea biodiversității și a ecosistemelor",
            compliant=True,
            technical_compliance_justification=(
                "Zona umedă construită utilizează exclusiv specii autohtone de macrofite (Phragmites australis și "
                "Typha latifolia), creând un micro-habitat umed fără specii alohtone invazive."
            ),
        ),
    ]


def build_mysmis_markdown_dossier(
    dossier: dict,
    narrative: GrantNarrative,
    plan: GrantFinancialPlan,
    etf: ETFScorecard,
    dnsh: List[DNSHObjectiveItem],
) -> str:
    """Generate a complete, copy-and-paste ready MySMIS 2021+ Application Dossier in Markdown."""
    p = dossier["uat_profile"]
    ch_rows = "\n".join(
        f"| {c.chapter_code} | {c.chapter_name} | {c.eligible_eur:,.2f} | {c.non_eligible_eur:,.2f} | **{c.total_eur:,.2f}** |"
        for c in plan.hg907_chapters
    )
    etf_rows = "\n".join(
        f"| {c.code} | {c.title} | **{c.score:.1f} / {c.max_score:.0f}** | {c.justification} |"
        for c in etf.criteria
    )
    dnsh_rows = "\n".join(
        f"| {item.objective_code} | {item.objective_name} | **DA (Conform)** | {item.technical_compliance_justification} |"
        for item in dnsh
    )

    wp_rows = ""
    if narrative.pachete_de_lucru:
        wp_rows = "\n".join(
            f"- **{wp.get('code', 'WP')}: {wp.get('title', '')}** (Durată: {wp.get('duration', 'L1-L12')})\n"
            f"  - *Livrabile cheie:* {wp.get('deliverables', '')}\n"
            f"  - *Responsabil:* {wp.get('responsible', 'Echipa EWB-RO & Primăria UAT')}"
            for wp in narrative.pachete_de_lucru
        )

    kpi_rows = ""
    if narrative.indicatori_monitorizare:
        kpi_rows = "\n".join(
            f"| {kpi.get('code', 'RCO')} | {kpi.get('name', '')} | **{kpi.get('target', '')}** | {kpi.get('source', '')} |"
            for kpi in narrative.indicatori_monitorizare
        )

    risk_rows = ""
    if narrative.matrice_riscuri:
        risk_rows = "\n".join(
            f"| {r.get('risk', '')} | {r.get('prob', 'Medie')} | {r.get('impact', 'Mediu')} | {r.get('mitigation', '')} |"
            for r in narrative.matrice_riscuri
        )

    os_list = "\n".join(f"- **{os_item}**" for os_item in narrative.obiective_specifice) if narrative.obiective_specifice else "- OS1: Implementarea conform normativelor tehnice în vigoare."

    return f"""# CERERE DE FINANȚARE MYSMIS 2021+ — FIȘĂ TEHNICO-FINANCIARĂ INTEGRATĂ
> **DRAFT DE PLANIFICARE — neverificat și nedepus.** Codul apelului și condițiile din șablon sunt orientative, nu confirmă existența unui apel deschis sau eligibilitatea proiectului. Verificați ghidul și datele oficiale ale apelului înainte de orice utilizare.

**Titlu Proiect:** {narrative.project_title or 'Modernizare și Reziliență Comunitară'}
**Apel de Proiecte:** `{plan.call_code}` — {plan.programme_name}
**Autoritate de Management:** {plan.managing_authority} ({plan.funding_source})
**Solicitant / Parteneriat:** UAT {p['uat_name']} (Județul {p['county']}, SIRUTA {p['siruta']}) în parteneriat cu **Asociația Ingineri Fără Frontiere România (EWB România)**
**Indice Vulnerabilitate Radar (RVI):** {p.get('rvi_score', 0):.1f} / 100 (`{p.get('priority_tier', 'CRITICAL')}`) · **Punctaj Grilă ETF Estimat:** **{etf.total_score:.1f} / 100 puncte** ({etf.status_label})

---

## 1. SINTEZA FINANCIARĂ ȘI CO-FINANȚAREA PROIECTULUI (EUR, fără TVA)
- **Valoare Brută Deviz Ingineresc (BOM):** `{plan.gross_bom_capex_eur:,.2f} EUR`
- **Deducere Aport în Natură / Stocuri CSR Alocate:** `-{plan.csr_in_kind_deduction_eur:,.2f} EUR`
- **Valoare Netă Investiție de Finanțat:** `{plan.net_investment_required_eur:,.2f} EUR`
- **Valoare Totală Eligibilă:** `{plan.eligible_expenditure_eur:,.2f} EUR`
- **Grant Nerambursabil Solicitat ({plan.grant_intensity_pct:.0f}%):** **`{plan.eu_grant_amount_eur:,.2f} EUR`** (Plafon apel: `{plan.max_grant_ceiling_eur:,.2f} EUR`)
- **Contribuție Proprie UAT ({plan.uat_cofinancing_pct:.0f}% eligibil + neeligibil):** **`{plan.uat_cofinancing_eur:,.2f} EUR`**

### Deviz General Structurat pe Capitole (conform HG nr. 907/2016)
| Capitol HG 907/2016 | Denumire Capitol Bugetar | Cheltuieli Eligibile (EUR) | Cheltuieli Neeligibile (EUR) | Total Capitol (EUR) |
| :--- | :--- | ---: | ---: | ---: |
{ch_rows}
| **TOTAL** | **TOTAL GENERAL INVESTIȚIE (NET DE CSR)** | **{plan.eligible_expenditure_eur:,.2f}** | **{plan.non_eligible_expenditure_eur:,.2f}** | **{plan.net_investment_required_eur:,.2f}** |

---

## 2. OBIECTIVELE PROIECTULUI (SMART)
### 2.1. Obiectivul General
{narrative.obiectiv_general}

### 2.2. Obiectivele Specifice
{os_list}

---

## 3. GRUPUL ȚINTĂ ȘI JUSTIFICAREA NEVOII
### 3.1. Grupul Țintă Direct și Indirect
{narrative.grup_tinta_cuantificat}

### 3.2. Justificarea Nevoii (INS RPL 2021 & Evidențe Naționale)
{narrative.justificarea_nevoii}

---

## 4. PLANUL DE IMPLEMENTARE PE PACHETE DE LUCRU (WORK PACKAGES)
{wp_rows or narrative.descrierea_activitatilor}

---

## 5. INDICATORI DE REALIZARE ȘI REZULTAT (MySMIS 2021+)
| Cod Indicator | Denumire Indicator Oficial | Țintă Asumată | Sursă de Verificare |
| :--- | :--- | :---: | :--- |
{kpi_rows or '| RCO 01 | Infrastructură comunitară implementată | 1 unitate | Proces-verbal recepție |'}

---

## 6. MATRICEA RISCURILOR ȘI MĂSURI DE MITIGARE
| Risc Identificat | Probabilitate | Impact | Măsură de Prevenire / Mitigare |
| :--- | :---: | :---: | :--- |
{risk_rows or '| Întârzieri furnizare componente | Medie | Mediu | Clauze contractuale ferme și stocuri CSR |'}

---

## 7. SUSTENABILITATE OPERAȚIONALĂ ȘI MONITORIZARE TELEMETRICĂ
{narrative.sustenabilitate}

---

## 8. FUNDAMENTAREA BUGETULUI ȘI EFICIENȚA COST-BENEFICIU
{narrative.buget_sumar}

---

## 9. AUTOEVALUAREA PUNCTAJULUI ÎN GRILA ETF (0–100 PUNCTE)
| Cod | Criteriu de Evaluare Tehnico-Financiară | Punctaj | Fundamentare Tehnică |
| :--- | :--- | :---: | :--- |
{etf_rows}
| **TOTAL** | **PUNCTAJ TOTAL ESTIMAT GRILĂ ETF (Prag minim: {etf.quality_threshold:.0f} pct)** | **{etf.total_score:.1f} / 100** | **{etf.status_label}** |

---

## 10. DECLARAȚIE DE CONFORMITATE DNSH (REGULAMENTUL UE 2020/852 ART. 17)
| Cod | Obiectiv de Mediu (Taxonomia UE) | Statut | Justificare Tehnică și Normativă |
| :--- | :--- | :---: | :--- |
{dnsh_rows}
"""


# =============================================================================
# DETERMINISTIC NARRATIVE BUILDER (WITH EXACT BOM & FINANCIAL INJECTION)
# =============================================================================

def _fallback_narrative(
    dossier: dict,
    funding_line: str,
    plan: GrantFinancialPlan,
    bom_res: Any,
    etf: ETFScorecard,
    idea_id: Optional[str] = None,
) -> GrantNarrative:
    p = dossier["uat_profile"]
    d = dossier.get("identified_deficits", {})
    ep = bom_res.engineering_parameters

    is_geothermal = plan.intervention_type == InterventionType.GEOTHERMAL.value
    is_offgrid = plan.intervention_type == InterventionType.OFFGRID_PV.value
    is_sanitation = plan.intervention_type == InterventionType.SANITATION.value
    is_education = plan.intervention_type == InterventionType.EDUCATION.value

    pv_kwp = getattr(ep, "pv_kwp", None) or getattr(ep, "solar_kwp", None) or 15.0
    batt_kwh = getattr(ep, "battery_kwh", None) or 30.0
    wetland_m2 = getattr(ep, "wetland_area_m2", None) or 250.0
    pe_count = getattr(ep, "connected_pe", None) or int(p.get("population", 1000) * (d.get("sanitation_percent", 30.0) / 100.0))
    stations = getattr(ep, "student_stations", None) or 16
    geo_mwth = getattr(ep, "geothermal_mwth", None) or 0.4
    pipe_len = getattr(ep, "pipeline_length_m", None) or 1750.0
    substations = getattr(ep, "thermal_substations_count", None) or 4

    san_pct = float(d.get("sanitation_percent", 30.0) or 30.0)
    off_pct = float(d.get("offgrid_percent", 30.0) or 30.0)
    edu_pct = float(d.get("education_risk_percent", 30.0) or 30.0)

    # 1. Project Title
    if is_geothermal:
        project_title = (
            f"Valorificarea resurselor geotermale locale pentru încălzire durabilă, tranziție justă și "
            f"reducerea sărăciei energetice în UAT {p['uat_name']}, Județul {p['county']}"
        )
    elif is_offgrid:
        project_title = (
            f"Sisteme fotovoltaice autonome off-grid și stocare LiFePO4 pentru electrificarea "
            f"gospodăriilor izolate din UAT {p['uat_name']}, Județul {p['county']}"
        )
    elif is_sanitation:
        project_title = (
            f"Stație ecologică descentralizată de fitodepurare macrovitală HSSF și decantoare Imhoff "
            f"pentru protecția apelor freatice în UAT {p['uat_name']}, Județul {p['county']}"
        )
    elif is_education:
        project_title = (
            f"Hub educațional digital modular containerizat EduPod NZEB pentru reducerea părăsirii timpurii "
            f"a școlii în UAT {p['uat_name']}, Județul {p['county']}"
        )
    else:
        project_title = (
            f"Program integrat de regenerare comunitară, autonomie energetică și infrastructură ecologică "
            f"pentru comunități vulnerabile în UAT {p['uat_name']}, Județul {p['county']}"
        )

    # 2. General Objective & Specific Objectives
    if is_geothermal:
        obiectiv_general = (
            f"Creșterea eficienței energetice și asigurarea accesului la energie termică regenerabilă curată și "
            f"la prețuri accesibile pentru {pe_count:,} locuitori și clădirile publice din UAT {p['uat_name']} "
            f"prin valorificarea zăcământului geotermal local conform Directivei UE RED III și Legii minelor nr. 85/2003."
        )
        obiective_specifice = [
            (
                f"OS1: Realizarea și echiparea stației termice primare cu schimbătoare de căldură cu plăci de titan "
                f"({geo_mwth:.1f} MWth) și grup de pompare/reinjecție în zăcământ în primele 8 luni de implementare."
            ),
            (
                f"OS2: Extinderea rețelei termice preizolate de transport și distribuție a energiei pe o lungime de "
                f"{pipe_len:.0f} m (SR EN 253) și racordarea a {substations} puncte termice secundare dotate cu M-Bus în 14 luni."
            ),
            (
                f"OS3: Reducerea emisiilor locale de gaze cu efect de seră cu minimum {round(geo_mwth * 1800 * 0.202, 1)} "
                f"tone CO₂ echivalent/an prin substituirea arderilor ineficiente de lemne și combustibili fosili."
            ),
        ]
        grup_tinta = (
            f"Grup țintă direct: {pe_count:,} locuitori din UAT {p['uat_name']} (dintre care minimum 35% familii "
            f"vulnerabile afectate de sărăcie energetică extremă pe timp de iarnă) și beneficiarii serviciilor "
            f"din 3 clădiri publice racordate (școală gimnazială, dispensar medical, sediu primărie). "
            f"Grup țintă indirect: Întreaga comunitate ({p.get('population', 1000):,} locuitori) care beneficiază "
            f"de un aer curat fără pulberi PM2.5/PM10 și de stabilitate a costurilor termice."
        )
        pachete_de_lucru = [
            {
                "code": "WP1",
                "title": "Studii de teren hidrogeologice, avize ANRM / SGA / APM și proiectare tehnică (DALI/PT)",
                "duration": "Luni 1-4",
                "deliverables": "Studiu debit/temperatură foraj, Aviz Gospodărirea Apelor NTPA-001, Acord Mediu, Proiect Tehnic",
                "responsible": "Ingineri Fără Frontiere România & Proiectant atestat ANRM",
            },
            {
                "code": "WP2",
                "title": "Achiziția și montajul schimbătoarelor de căldură titan și grupului de reinjecție",
                "duration": "Luni 5-9",
                "deliverables": "Schimbătoare titan SR EN 12975/14511, degazor primar, electropompe reinjecție Legea 85/2003",
                "responsible": "Furnizor tehnologic & Executant C+M",
            },
            {
                "code": "WP3",
                "title": "Execuția rețelei termice preizolate și a modulelor secundare M-Bus",
                "duration": "Luni 8-14",
                "deliverables": f"{pipe_len:.0f} m conducte SR EN 253 montate subteran, {substations} stații de transfer termic",
                "responsible": "Constructor rețele termice & Diriginte de șantier",
            },
            {
                "code": "WP4",
                "title": "Probe de presiune hidraulică, integrare telemetrie SCADA/LoRaWAN și recepție",
                "duration": "Luni 13-16",
                "deliverables": "Proces-verbal recepție terminare lucrări, senzori temperatură/debit conectați în PSAN Radar",
                "responsible": "Comisie recepție UAT & Experți EWB-RO",
            },
        ]
        indicatori_monitorizare = [
            {"code": "RCO 01", "name": "Capacitate nouă de producție energie termică regenerabilă", "target": f"{geo_mwth:.1f} MWth", "source": "Fișă tehnică echipament"},
            {"code": "RCO 02", "name": "Lungimea rețelei de termoficare nou construite", "target": f"{pipe_len:.0f} m", "source": "Proces-verbal recepție rețea"},
            {"code": "RCR 01", "name": "Emisii anuale de gaze cu efect de seră evitate", "target": f"{round(geo_mwth * 1800 * 0.202, 1)} t CO₂/an", "source": "Bilanț termoenergetic"},
            {"code": "RCR 02", "name": "Populație care beneficiază de energie curată sigură", "target": f"{pe_count:,} locuitori", "source": "Registru abonați UAT"},
        ]
        matrice_riscuri = [
            {"risk": "Fluctuații de debit sau mineralizare la forajul ANRM", "prob": "Redusă", "impact": "Mediu", "mitigation": "Teste hidrodinamice de 72h și schimbătoare titan cu toleranță mare la coroziune."},
            {"risk": "Depuneri de calcar pe circuitul primar geotermal", "prob": "Medie", "impact": "Mediu", "mitigation": "Sistem automat de spălare chimică CIP și monitorizare delta T prin LoRaWAN."},
            {"risk": "Întârzieri la avizul de gospodărire a apelor", "prob": "Medie", "impact": "Redus", "mitigation": "Demarare anticipată a documentației cu suportul experților EWB-RO."},
        ]
    elif is_offgrid:
        obiectiv_general = (
            f"Electrificarea durabilă și eradicarea sărăciei energetice extreme pentru gospodăriile izolate din "
            f"UAT {p['uat_name']} prin instalarea de micro-sisteme fotovoltaice off-grid și stocare sigură LiFePO4."
        )
        obiective_specifice = [
            f"OS1: Montarea a {pv_kwp:.1f} kWp panouri fotovoltaice monocristaline Tier-1 pentru gospodăriile izolate în termen de 6 luni.",
            f"OS2: Instalarea a {batt_kwh:.1f} kWh capacitate de stocare LiFePO4 (80% DoD, SR EN 62124) asigurând autonomie de iarnă în 8 luni.",
            f"OS3: Certificarea instalațiilor electrice interioare prin măsurători PRAM sub atestat ANRE IIA/IIB în termen de 10 luni.",
        ]
        grup_tinta = (
            f"Grup țintă direct: {int(ep.target_households or 15)} gospodării rurale izolate ({int(ep.target_households or 15) * 3} persoane) "
            f"lipsite complet de acces la Rețeaua Electrică de Distribuție (SEN). Grup indirect: Întreaga comunitate rurală."
        )
        pachete_de_lucru = [
            {"code": "WP1", "title": "Audit tehnic de teren și proiectare electrică conform I7/2011", "duration": "Luni 1-2", "deliverables": "Fișe energetice per gospodărie și dosar tehnic de montaj", "responsible": "Echipa tehnică EWB-RO"},
            {"code": "WP2", "title": "Achiziție panouri fotovoltaice, baterii LiFePO4 și invertoare hibride", "duration": "Luni 3-4", "deliverables": "Echipamente recepționate cu certificate CE și garanții de conformitate", "responsible": "Responsabil achiziții UAT"},
            {"code": "WP3", "title": "Instalare structuri fixare, cablare DC/AC și tablouri protecție", "duration": "Luni 5-8", "deliverables": "Instalații fotovoltaice montate și operaționale", "responsible": "Electricieni autorizați ANRE"},
            {"code": "WP4", "title": "Încercări PRAM, integrare senzori telemetrie LoRaWAN și instruire", "duration": "Luni 9-10", "deliverables": "Buletine PRAM și noduri IoT raportând în platforma PSAN", "responsible": "Ingineri EWB-RO"},
        ]
        indicatori_monitorizare = [
            {"code": "RCO 01", "name": "Capacitate nouă de producție energie solară instalată", "target": f"{pv_kwp:.1f} kWp", "source": "Buletin PRAM și proces-verbal"},
            {"code": "RCO 02", "name": "Gospodării deconectate de la sărăcie energetică", "target": f"{int(ep.target_households or 15)} gospodării", "source": "Registru gospodării UAT"},
            {"code": "RCR 01", "name": "Reducere emisii CO2 echivalent", "target": f"{pv_kwp * 1150 * 0.000265:.2f} t CO₂/an", "source": "Raport monitorizare senzori"},
        ]
        matrice_riscuri = [
            {"risk": "Acces dificil pe drumuri de pământ în sezon ploios", "prob": "Medie", "impact": "Mediu", "mitigation": "Utilizarea vehiculelor 4x4 de teren EWB-RO și planificare pe timp uscat."},
            {"risk": "Utilizare incorectă a echipamentelor de către beneficiari", "prob": "Medie", "impact": "Mediu", "mitigation": "Ghid ilustrat pe înțelesul tuturor și instruire directă la punerea în funcțiune."},
        ]
    elif is_sanitation:
        obiectiv_general = (
            f"Îmbunătățirea sănătății publice și protecția corpurilor de apă freatică în UAT {p['uat_name']} "
            f"prin epurarea biologică pasivă a apelor uzate menajere conform HG 188/2002 (NTPA-001/011)."
        )
        obiective_specifice = [
            f"OS1: Realizarea lucrărilor de terasament și impermeabilizare cu geomembrană HDPE 1.5 mm pe {wetland_m2:.0f} m² în primele 4 luni.",
            f"OS2: Montarea decantorului primar septic Imhoff și a patului filtrant de pietriș selecționat în luna 6.",
            f"OS3: Plantarea macrofitelor autohtone Phragmites australis și obținerea unui efluent epurat (CBO5 ≤ 25 mg/L) în luna 10.",
        ]
        grup_tinta = f"Grup direct: {pe_count:,} locuitori echivalenți deserviți de sistemul descentralizat de canalizare ecologică."
        pachete_de_lucru = [
            {"code": "WP1", "title": "Studiu geotehnic, aviz Gospodărirea Apelor și proiectare tehnică", "duration": "Luni 1-3", "deliverables": "Aviz de gospodărire a apelor și DALI/PT", "responsible": "EWB-RO & Hidrotehnician"},
            {"code": "WP2", "title": "Terasamente, așternere geotextil și sudură geomembrană HDPE", "duration": "Luni 4-6", "deliverables": "Bazin impermeabilizat și probat la etanșeitate", "responsible": "Constructor specializat"},
            {"code": "WP3", "title": "Instalare decantor Imhoff și umplutură pat de filtrare HSSF", "duration": "Luni 6-8", "deliverables": "Mediu filtrant gradat și conducte de distribuție montate", "responsible": "Echipă lucrări tehnice"},
            {"code": "WP4", "title": "Plantare stuf Phragmites australis, probe analitice și recepție", "duration": "Luni 9-11", "deliverables": "Buletin analiză efluent NTPA-001 și recepție", "responsible": "Specialist mediu & UAT"},
        ]
        indicatori_monitorizare = [
            {"code": "RCO 01", "name": "Capacitate stație de epurare ecologică", "target": f"{pe_count:,} l.e.", "source": "Proces-verbal recepție"},
            {"code": "RCO 02", "name": "Suprafață zonă umedă construită HSSF", "target": f"{wetland_m2:.0f} m²", "source": "Carte tehnică construcție"},
            {"code": "RCR 01", "name": "Conformitate efluent cu NTPA-001 (CBO5)", "target": "≤ 25 mg/L", "source": "Buletin analiză laborator acreditat"},
        ]
        matrice_riscuri = [
            {"risk": "Prindere deficitară a rizomilor de stuf în primul sezon", "prob": "Redusă", "impact": "Mediu", "mitigation": "Plantare primăvara din pepiniere locale și menținere nivel optim apă."},
            {"risk": "Infiltrații prin deteriorarea geomembranei", "prob": "Redusă", "impact": "Ridicat", "mitigation": "Strat dublu de geotextil de protecție 500g/m² și testare scânteie la suduri."},
        ]
    elif is_education:
        obiectiv_general = (
            f"Prevenirea părăsirii timpurii a școlii și reducerea decalajului digital pentru elevii din UAT {p['uat_name']} "
            f"prin operaționalizarea unui hub educațional modular NZEB complet echipat IT și autonom energetic."
        )
        obiective_specifice = [
            f"OS1: Amenajarea platformei și amplasarea containerului NZEB termoizolat ISO 6346 în primele 3 luni.",
            f"OS2: Dotarea hub-ului cu {stations} stații de lucru informatice, conexiune satelit și panouri PV în luna 5.",
            f"OS3: Desfășurarea programului educațional remedial și ateliere STEM pentru minimum 50 de elevi în primele 12 luni.",
        ]
        grup_tinta = f"Grup direct: {stations * 3} elevi în risc de abandon școlar și 6 cadre didactice din comună."
        pachete_de_lucru = [
            {"code": "WP1", "title": "Autorizare amplasament și pregătire fundație modulară", "duration": "Luni 1-2", "deliverables": "Certificat urbanism și soclu pregătit", "responsible": "UAT & Proiectant"},
            {"code": "WP2", "title": "Conversie container ISO 6346 și termoizolație NZEB C107", "duration": "Luni 2-4", "deliverables": "Modul EduPod finisat și termoizolat", "responsible": "Furnizor modular"},
            {"code": "WP3", "title": "Instalare sistem solar integrat și echipamente digitale", "duration": "Luni 4-5", "deliverables": "Calculatoare, rețea Wi-Fi și ecran interactiv montate", "responsible": "Echipă IT & EWB-RO"},
            {"code": "WP4", "title": "Lansare activități curriculare și monitorizare frecvență", "duration": "Luni 6-12", "deliverables": "Catalog prezență și rapoarte progres școlar", "responsible": "Școala parteneră"},
        ]
        indicatori_monitorizare = [
            {"code": "RCO 01", "name": "Hub-uri educaționale NZEB funcționale", "target": "1 unitate", "source": "Proces-verbal recepție"},
            {"code": "RCO 02", "name": "Stații digitale de învățare operaționalizate", "target": f"{stations} stații", "source": "Registru inventar școală"},
            {"code": "RCR 01", "name": "Elevi participanți la activități remediale", "target": f"{stations * 3} elevi", "source": "Rapoarte prezență MATE"},
        ]
        matrice_riscuri = [
            {"risk": "Frecvență scăzută a elevilor din zone izolate", "prob": "Medie", "impact": "Mediu", "mitigation": "Corelare orar cu microbuzul școlar și gustare caldă oferită în program."},
        ]
    else:
        # Integrated
        obiectiv_general = (
            f"Regenerarea durabilă a comunității marginalizate din UAT {p['uat_name']} prin acces integrat la "
            f"energie solară, epurare ecologică a apei și educație digitală modernă (FSE+/FEDR)."
        )
        obiective_specifice = [
            f"OS1: Asigurarea independenței energetice solare pentru gospodării izolate prin {pv_kwp:.1f} kWp PV și stocare LiFePO4 în 8 luni.",
            f"OS2: Epurarea ecologică a apelor menajere pentru {pe_count} locuitori echivalenți prin fitodepurare HSSF în 10 luni.",
            f"OS3: Operaționalizarea centrului EduPod cu {stations} posturi digitale pentru 60 de elevi în 12 luni.",
        ]
        grup_tinta = f"Grup direct: {p.get('population', 1000):,} locuitori ai comunei {p['uat_name']}, cu prioritate gospodăriile defavorizate."
        pachete_de_lucru = [
            {"code": "WP1", "title": "Studii tehnice integrate și avizare de mediu / energie", "duration": "Luni 1-3", "deliverables": "DALI/PT integrat și avize", "responsible": "EWB-RO"},
            {"code": "WP2", "title": "Execuție micro-rețea fotovoltaică și stocare LiFePO4", "duration": "Luni 4-7", "deliverables": "Sistem solar montat conform SR EN 62124", "responsible": "Echipă tehnică"},
            {"code": "WP3", "title": "Construcție stație de fitodepurare macrovitală HSSF", "duration": "Luni 6-10", "deliverables": "Bazin de stuf și decantoare operaționale", "responsible": "Constructor"},
            {"code": "WP4", "title": "Instalare hub EduPod, telemetrie LoRaWAN și recepție", "duration": "Luni 9-12", "deliverables": "Hub digital funcțional și senzori integrați", "responsible": "Comisie recepție"},
        ]
        indicatori_monitorizare = [
            {"code": "RCO 01", "name": "Capacitate regenerabilă fotovoltaică instalată", "target": f"{pv_kwp:.1f} kWp", "source": "Buletin PRAM"},
            {"code": "RCO 02", "name": "Populație deservită de epurare ecologică", "target": f"{pe_count} l.e.", "source": "Recepție tehnică"},
            {"code": "RCO 03", "name": "Hub digital educațional NZEB", "target": "1 unitate", "source": "Registru școlar"},
        ]
        matrice_riscuri = [
            {"risk": "Coordonarea concomitentă a trei șantiere tehnice", "prob": "Medie", "impact": "Mediu", "mitigation": "Management integrat de proiect asigurat pro bono de EWB-RO."},
        ]

    # Sections narrative text
    justificare = (
        f"Unitatea Administrativ-Teritorială {p['uat_name']}, județul {p['county']} (cod SIRUTA {p['siruta']}), "
        f"înregistrează o populație stabilă de {p.get('population', 1000):,} locuitori distribuită în {p.get('households_total', 300):,} "
        f"gospodării și prezintă un Indice de Vulnerabilitate Radar (RVI) de {p.get('rvi_score', 50.0):.1f}/100, "
        f"fiind încadrată în nivelul de urgență {p.get('priority_tier', 'CRITICAL')}. Conform datelor oficiale ale Institutului "
        f"Național de Statistică (Recensământul Populației și Locuințelor RPL 2021), {san_pct:.1f}% "
        f"dintre locuințele ocupate sunt lipsite de acces la rețele publice de canalizare sau sisteme autorizate. "
        f"În paralel, evidențele Ministerului Energiei («România fără Lumină») confirmă că {off_pct:.1f}% "
        f"dintre gospodării se află în sărăcie energetică extremă, iar raportările MATE/SIIIR indică un risc educațional "
        f"de {edu_pct:.1f}%.{' UAT-ul dispune de asemenea de potențial geotermal confirmat de evidențele ANRM.' if is_geothermal else ''} "
        f"Această realitate documentată justifică pe deplin intervenția prin apelul «{plan.call_code}» ({plan.programme_name})."
    )

    activitati = (
        f"Proiectul implementat în parteneriat cu Asociația Ingineri Fără Frontiere România (EWB România) cuprinde "
        f"patru pachete de lucru (Work Packages) coordonate cu etapele HG nr. 907/2016: "
        f"WP1 — Proiectare tehnică (DALI/PT), studii topografice/geotehnice și obținerea avizelor de mediu și urbanism; "
        f"WP2 & WP3 — Achiziția de echipamente de înaltă performanță tehnologică și execuția lucrărilor de construcții-montaj "
        f"conform standardelor specifice în vigoare; "
        f"WP4 — Probe tehnologice de presiune și verificări PRAM autorizate ANRE, integrarea senzorilor de telemetrie "
        f"SCADA/LoRaWAN în platforma PSAN Radar și instruirea operatorilor locali din cadrul primăriei."
    )

    rezultate = (
        f"Prin implementarea investiției, UAT {p['uat_name']} va atinge obiective clare și măsurabile: "
        f"punerea în funcțiune a infrastructurii dimensionate determinist conform devizului general ({plan.net_investment_required_eur:,.2f} EUR), "
        f"asigurarea durabilității pe minimum 5 ani de la finalizare și îndeplinirea integrală a indicatorilor asumați "
        f"în acordul de finanțare prin mecanismul MySMIS 2021+."
    )

    sustenabilitate = (
        f"Sustenabilitatea tehnică și financiară pe o perioadă de durabilitate de minimum 5 ani (Regulamentul UE 2021/1060 Art. 65) "
        f"este asigurată prin simplitatea constructivă și mentenanța redusă a soluțiilor tehnice adoptate. "
        f"Monitorizarea continuă prin nodurile IoT LoRaWAN transmise în platforma deschisă PSAN Radar permite detectarea timpurie "
        f"a oricăror deviații de parametri operaționali, beneficiind de asistența voluntară de specialitate a inginerilor EWB România."
    )

    buget = (
        f"Valoarea brută a devizului tehnic dimensionat conform standardelor în vigoare este de "
        f"{plan.gross_bom_capex_eur:,.2f} EUR (fără TVA). Prin alocarea stocurilor corporative din Mecanismul "
        f"CSR în valoare netă de {plan.csr_in_kind_deduction_eur:,.2f} EUR, necesarul financiar net al proiectului "
        f"este de {plan.net_investment_required_eur:,.2f} EUR, din care {plan.eligible_expenditure_eur:,.2f} EUR "
        f"reprezintă cheltuieli eligibile conform HG nr. 907/2016. Finanțarea nerambursabilă solicitată "
        f"({plan.grant_intensity_pct:.0f}%) este de {plan.eu_grant_amount_eur:,.2f} EUR, contribuția proprie "
        f"a UAT {p['uat_name']} fiind de doar {plan.uat_cofinancing_eur:,.2f} EUR, proiectul obținând un punctaj "
        f"în Grila ETF estimat la {etf.total_score:.1f}/100 puncte."
    )

    dnsh_matrix = build_dnsh_compliance_matrix(p["uat_name"], bom_res)

    narrative = GrantNarrative(
        funding_line=funding_line,
        project_title=project_title,
        obiectiv_general=obiectiv_general,
        obiective_specifice=obiective_specifice,
        grup_tinta_cuantificat=grup_tinta,
        pachete_de_lucru=pachete_de_lucru,
        indicatori_monitorizare=indicatori_monitorizare,
        matrice_riscuri=matrice_riscuri,
        justificarea_nevoii=justificare,
        descrierea_activitatilor=activitati,
        rezultate_si_indicatori=rezultate,
        sustenabilitate=sustenabilitate,
        buget_sumar=buget,
        generated_by="fallback-template",
        idea_id=idea_id,
        financial_plan=plan,
        etf_scorecard=etf,
        dnsh_matrix=dnsh_matrix,
    )
    narrative.mysmis_markdown_export = build_mysmis_markdown_dossier(
        dossier, narrative, plan, etf, dnsh_matrix
    )
    return narrative


# =============================================================================
# LLM CLIENT
# =============================================================================

def _build_user_prompt(
    dossier: dict,
    funding_line: str,
    plan: GrantFinancialPlan,
    etf: ETFScorecard,
    idea_id: Optional[str] = None,
) -> str:
    return (
        f"Redactează secțiunile narative ale unei cereri de finanțare MySMIS 2021+ pentru linia «{funding_line}» "
        f"(Cod apel: {plan.call_code}, Tip intervenție: {plan.intervention_type}, "
        f"Grant nerambursabil: {plan.eu_grant_amount_eur:,.2f} EUR, "
        f"Cofinanțare UAT: {plan.uat_cofinancing_eur:,.2f} EUR, Scor ETF: {etf.total_score}/100) "
        f"pe baza următorului dosar de vulnerabilitate (JSON):\n"
        f"{json.dumps(dossier, ensure_ascii=False, indent=2)}\n\n"
        "Răspunde STRICT cu un obiect JSON valid conținând aceste chei în limba română:\n"
        "project_title, obiectiv_general, obiective_specifice (array de 3 stringuri), "
        "grup_tinta_cuantificat, justificarea_nevoii, descrierea_activitatilor, "
        "rezultate_si_indicatori, sustenabilitate, buget_sumar."
    )


async def _request_llm(prompt: str) -> str:
    """Call the local LLM (Ollama or OpenAI-compatible) and return raw text."""
    async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
        if LLM_API_MODE == "openai":
            resp = await client.post(
                f"{LLM_BASE_URL.rstrip('/')}/v1/chat/completions",
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.4,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        resp = await client.post(
            f"{LLM_BASE_URL.rstrip('/')}/api/generate",
            json={
                "model": LLM_MODEL,
                "system": SYSTEM_PROMPT,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.4},
            },
        )
        resp.raise_for_status()
        return resp.json()["response"]


async def _call_llm(prompt: str) -> str:
    """Use cached responses and fail fast while the upstream circuit is open."""
    global _llm_failures, _llm_circuit_opened_at
    now = time.monotonic()
    if _llm_circuit_opened_at and now - _llm_circuit_opened_at < LLM_CIRCUIT_RESET_SECONDS:
        raise RuntimeError("LLM circuit breaker is open")
    cache_key = "psan:llm:" + hashlib.sha256(
        f"{LLM_API_MODE}:{LLM_MODEL}:{prompt}".encode("utf-8")
    ).hexdigest()
    cached = await cache_get_json(cache_key)
    if cached is not None:
        return str(cached)
    try:
        result = await _request_llm(prompt)
    except Exception:
        _llm_failures += 1
        if _llm_failures >= LLM_CIRCUIT_FAILURES:
            _llm_circuit_opened_at = now
            _llm_failures = 0
        raise
    _llm_failures = 0
    _llm_circuit_opened_at = 0.0
    await cache_set_json(cache_key, result, ttl_seconds=LLM_CACHE_TTL)
    return result


def _extract_json(text: str) -> dict:
    """Extract the first JSON object from an LLM response."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in LLM response.")
    return json.loads(text[start:end + 1])


# =============================================================================
# PUBLIC API
# =============================================================================

async def draft_grant_narrative(
    dossier: dict,
    funding_line: str = "PoIDS",
    idea_id: Optional[str] = None,
) -> GrantNarrative:
    """
    Draft the EU grant narrative, HG 907/2016 financial plan, ETF scorecard,
    DNSH compliance matrix, and MySMIS 2021+ Markdown dossier for a UAT.
    """
    plan, bom_res = compute_grant_financial_plan(dossier, funding_line, idea_id=idea_id)
    etf = compute_etf_scorecard(dossier, plan)
    dnsh_matrix = build_dnsh_compliance_matrix(dossier["uat_profile"]["uat_name"], bom_res)

    try:
        raw = await _call_llm(_build_user_prompt(dossier, funding_line, plan, etf, idea_id=idea_id))
        sections = _extract_json(raw)

        # Baseline fallback to preserve robust defaults for any missing key in LLM output
        base = _fallback_narrative(dossier, funding_line, plan, bom_res, etf, idea_id=idea_id)

        narrative = GrantNarrative(
            funding_line=funding_line,
            project_title=str(sections.get("project_title") or base.project_title),
            obiectiv_general=str(sections.get("obiectiv_general") or base.obiectiv_general),
            obiective_specifice=list(sections.get("obiective_specifice") or base.obiective_specifice),
            grup_tinta_cuantificat=str(sections.get("grup_tinta_cuantificat") or base.grup_tinta_cuantificat),
            pachete_de_lucru=base.pachete_de_lucru,
            indicatori_monitorizare=base.indicatori_monitorizare,
            matrice_riscuri=base.matrice_riscuri,
            justificarea_nevoii=str(sections.get("justificarea_nevoii") or base.justificarea_nevoii),
            descrierea_activitatilor=str(sections.get("descrierea_activitatilor") or base.descrierea_activitatilor),
            rezultate_si_indicatori=str(sections.get("rezultate_si_indicatori") or base.rezultate_si_indicatori),
            sustenabilitate=str(sections.get("sustenabilitate") or base.sustenabilitate),
            buget_sumar=str(sections.get("buget_sumar") or base.buget_sumar),
            generated_by="llm",
            idea_id=idea_id,
            financial_plan=plan,
            etf_scorecard=etf,
            dnsh_matrix=dnsh_matrix,
        )
        narrative.mysmis_markdown_export = build_mysmis_markdown_dossier(
            dossier, narrative, plan, etf, dnsh_matrix
        )
        return narrative
    except Exception as exc:
        logger.warning(
            "llm_fallback",
            error_type=exc.__class__.__name__,
            error=str(exc),
            funding_line=funding_line,
        )
        return _fallback_narrative(dossier, funding_line, plan, bom_res, etf, idea_id=idea_id)
