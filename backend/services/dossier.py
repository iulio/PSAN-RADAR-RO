"""Deterministic UAT intervention and funding dossier generation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from data_provenance import build_uat_data_quality
from services.geospatial import get_data_quality_metadata

class UATProfile(BaseModel):
    siruta: int = Field(..., description="Unique Romanian administrative code")
    uat_name: str = Field(..., description="Name of the UAT")
    county: str = Field(..., description="County")
    population: int = Field(..., description="Total population")
    households_total: int = Field(..., description="Total registered households")
    rvi_score: float = Field(..., ge=0, le=100, description="Radar Vulnerability Index (0-100)")
    priority_tier: str = Field(..., description="Priority tier: CRITICAL, HIGH, or MODERATE")
    has_geothermal: bool = Field(False, description="Whether UAT intersects active ANRM geothermal concessions")
    geothermal_licenses_count: int = Field(0, description="Number of active geothermal concessions")
    geothermal_operators: List[str] = Field(default_factory=list, description="Operators holding geothermal licenses")
    geothermal_perimeters: List[str] = Field(default_factory=list, description="Names of active geothermal perimeters")


class IdentifiedDeficits(BaseModel):
    sanitation_percent: float = Field(..., ge=0, le=100, description="Percentage of households without sanitation")
    offgrid_percent: float = Field(..., ge=0, le=100, description="Percentage of off-grid/unelectrified households")
    education_risk_percent: float = Field(..., ge=0, le=100, description="Percentage representing dropout risk")


class RecommendedIntervention(BaseModel):
    description: str = Field(..., description="Concrete technical solution")
    condition: str = Field(..., description="Condition that triggers this intervention")


class EligibleEuFundingLine(BaseModel):
    name: str = Field(..., description="Name of the EU funding line")
    description: Optional[str] = Field(None, description="Brief description of the funding line")
    programme_key: str = Field("PoIDS", description="Canonical key for grant-narrative endpoint")
    call_code: str = Field("PEO/PoIDS/P02/FSE+/FEDR/2025", description="Official MySMIS / PNRR call code")
    managing_authority: str = Field("MIPE — Autoritatea de Management PoIDS", description="Managing Authority")
    funding_source: str = Field("FSE+ & FEDR", description="EU / National funding source")
    grant_intensity_pct: float = Field(98.0, description="Non-reimbursable grant rate (%)")
    uat_cofinancing_pct: float = Field(2.0, description="Applicant UAT co-financing rate (%)")
    max_grant_eur: float = Field(2000000.0, description="Maximum grant ceiling (EUR)")
    estimated_etf_score: float = Field(85.0, description="Estimated MySMIS ETF grid score (0-100)")
    eligibility_status: str = Field("ELIGIBIL PRIORITAR", description="ELIGIBIL PRIORITAR | ELIGIBIL COMPLEMENTAR")


class EngineeringJustification(BaseModel):
    text: str = Field(..., description="Pre-written paragraph synthesizing the local deficits for grant proposals")


class EUProjectDossier(BaseModel):
    uat_profile: UATProfile
    identified_deficits: IdentifiedDeficits
    recommended_interventions: List[RecommendedIntervention]
    eligible_eu_funding_lines: List[EligibleEuFundingLine]
    engineering_justification: EngineeringJustification
    data_quality: Dict[str, Any]


def generate_dossier_for_uat(uat_props: Dict[str, Any]) -> EUProjectDossier:
    """Generate a deterministic EU project dossier and multi-programme funding matrix for a UAT."""
    rvi = float(uat_props["rvi_score"])
    i_san = float(uat_props["i_sanitation"])
    i_eng = float(uat_props["i_energy"])
    i_edu = float(uat_props["i_education"])
    i_marg = float(uat_props.get("i_marginalization", 0.45))

    has_geothermal = bool(uat_props.get("has_geothermal", False))
    geo_count = int(uat_props.get("geothermal_licenses_count", 0))
    geo_operators = list(uat_props.get("geothermal_operators") or [])
    geo_perimeters = list(uat_props.get("geothermal_perimeters") or [])

    uat_profile = UATProfile(
        siruta=int(uat_props["siruta"]),
        uat_name=str(uat_props["uat_name"]),
        county=str(uat_props["county"]),
        population=int(uat_props["population"]),
        households_total=int(uat_props["households_total"]),
        rvi_score=rvi,
        priority_tier=str(uat_props["priority_tier"]),
        has_geothermal=has_geothermal,
        geothermal_licenses_count=geo_count,
        geothermal_operators=geo_operators,
        geothermal_perimeters=geo_perimeters,
    )

    identified_deficits = IdentifiedDeficits(
        sanitation_percent=round(i_san * 100.0, 2),
        offgrid_percent=round(i_eng * 100.0, 2),
        education_risk_percent=round(i_edu * 100.0, 2),
    )

    recommended_interventions: List[RecommendedIntervention] = []
    if i_eng >= 0.25:
        recommended_interventions.append(
            RecommendedIntervention(
                description="Kit Fotovoltaic Off-Grid (3–5 kWp) + Stocare LiFePO4 (DoD 80%, SR EN 62124 / I7/2011) pentru gospodăriile izolate",
                condition=f"i_energy = {i_eng:.2f} (≥ 0.25)",
            )
        )
    if i_san >= 0.25:
        recommended_interventions.append(
            RecommendedIntervention(
                description="Stație Descentralizată de Fitodepurare HSSF cu Macrofite + Decantor Imhoff (conform HG 188/2002 NTPA-001/011)",
                condition=f"i_sanitation = {i_san:.2f} (≥ 0.25)",
            )
        )
    if i_edu >= 0.25:
        recommended_interventions.append(
            RecommendedIntervention(
                description="Centru Comunitar Digital EduPod Containerizat NZEB (ISO 6346 / C107) autonom solar",
                condition=f"i_education = {i_edu:.2f} (≥ 0.25)",
            )
        )
    if has_geothermal:
        operators_str = f"Titular licență ANRM: {', '.join(geo_operators)}" if geo_operators else "Zăcământ hidrotermal cartografiat"
        recommended_interventions.append(
            RecommendedIntervention(
                description=(
                    f"Sistem Centralizat/Descentralizat de Termoficare Geotermală & Schimbătoare de Căldură Titan "
                    f"({operators_str} · {geo_count} perimetre active conform Legii minelor 85/2003)"
                ),
                condition=f"Resursă Geotermală ANRM Activă ({geo_count} perimetre)",
            )
        )

    base_etf = round(min(96.0, 74.0 + (rvi / 100.0) * 16.0 + i_marg * 6.0), 1)
    eligible_eu_funding_lines: List[EligibleEuFundingLine] = []

    # 1. PoIDS 2021-2027 (Integrated Social & Community Infrastructure)
    eligible_eu_funding_lines.append(
        EligibleEuFundingLine(
            name="PoIDS 2021–2027 — Dezvoltare Locală în Comunități Rurale Marginalizate",
            description="Finanțare integrată FSE+/FEDR (98% grant, 2% UAT) pentru micro-rețele PV, fitodepurare și centre comunitare.",
            programme_key="PoIDS",
            call_code="PEO/PoIDS/P02/FSE+/FEDR/2025",
            managing_authority="MIPE — Autoritatea de Management PoIDS",
            funding_source="FSE+ & FEDR (Reg. UE 2021/1060)",
            grant_intensity_pct=98.0,
            uat_cofinancing_pct=2.0,
            max_grant_eur=2000000.0,
            estimated_etf_score=round(min(98.0, base_etf + (3.0 if rvi >= 50 else 0.0)), 1),
            eligibility_status="ELIGIBIL PRIORITAR" if rvi >= 50 or i_marg >= 0.45 else "ELIGIBIL COMPLEMENTAR",
        )
    )

    # 2. Fondul pentru Modernizare / AFM (Off-Grid Solar PV & BESS)
    if i_eng >= 0.20:
        eligible_eu_funding_lines.append(
            EligibleEuFundingLine(
                name="Fondul pentru Modernizare / AFM — Sisteme Fotovoltaice Gospodării Izolate",
                description="Grant 100% nerambursabil pentru electrificarea gospodăriilor neconectate la SEN (SR EN 62124 / Legea 50/1991 Art. 11m).",
                programme_key="Fondul pentru Modernizare",
                call_code="FM-AFM-OFFGRID-I7-2025",
                managing_authority="Ministerul Energiei & AFM",
                funding_source="Fondul pentru Modernizare (Directiva UE 2018/410)",
                grant_intensity_pct=100.0,
                uat_cofinancing_pct=0.0,
                max_grant_eur=500000.0,
                estimated_etf_score=round(min(98.0, 75.0 + i_eng * 22.0), 1),
                eligibility_status="ELIGIBIL PRIORITAR" if i_eng >= 0.45 else "ELIGIBIL COMPLEMENTAR",
            )
        )

    # 3. Fondul pentru Modernizare — Geotermie (pentru UAT-uri cu zăcăminte geotermale ANRM)
    if has_geothermal:
        eligible_eu_funding_lines.append(
            EligibleEuFundingLine(
                name="Fondul pentru Modernizare — Programul Cheie 1: Energie din surse regenerabile (Geotermie)",
                description=(
                    "Finanțare nerambursabilă 100% pentru foraje de producție/reinjecție, stații de degazare, "
                    "schimbătoare de căldură titan și extinderea rețelelor inteligente de termoficare bazate pe ape geotermale."
                ),
                programme_key="FondModernizare",
                call_code="FM/PC1/RES-GEO/2025",
                managing_authority="Ministerul Energiei",
                funding_source="Modernisation Fund (Reg. UE 2020/1001)",
                grant_intensity_pct=100.0,
                uat_cofinancing_pct=0.0,
                max_grant_eur=15000000.0,
                estimated_etf_score=round(min(98.0, base_etf + 8.0), 1),
                eligibility_status="ELIGIBIL PRIORITAR",
            )
        )
        eligible_eu_funding_lines.append(
            EligibleEuFundingLine(
                name=f"Programul Regional 2021–2027 ({uat_props['county']}) — Eficiență Energetică & Resurse Geotermale Locale",
                description="Granturi FEDR (98% intensitate) pentru încălzirea clădirilor publice și a comunităților din bazine geotermale.",
                programme_key="PR",
                call_code="PR/P03/FEDR/GEO/2025",
                managing_authority="Agenția pentru Dezvoltare Regională (ADR)",
                funding_source="FEDR (Reg. UE 2021/1060)",
                grant_intensity_pct=98.0,
                uat_cofinancing_pct=2.0,
                max_grant_eur=5000000.0,
                estimated_etf_score=round(min(96.0, base_etf + 5.0), 1),
                eligibility_status="ELIGIBIL PRIORITAR",
            )
        )

    # 3. PNRR C1 / AFIR DR-27 (Decentralized Constructed Wetlands NTPA-001/011)
    if i_san >= 0.25:
        eligible_eu_funding_lines.append(
            EligibleEuFundingLine(
                name="PNRR C1 / AFIR DR-27 — Stații Ecologice de Fitodepurare NTPA-001/011 (<2.000 l.e.)",
                description="Finanțare 95% nerambursabilă pentru epurare extensivă HSSF și decantoare Imhoff în comune fără canalizare.",
                programme_key="AFIR Fitodepurare",
                call_code="AFIR-DR27-PNRR-C1-APA",
                managing_authority="AFIR & MMAP",
                funding_source="FEADR & PNRR C1 Managementul Apei",
                grant_intensity_pct=95.0,
                uat_cofinancing_pct=5.0,
                max_grant_eur=1500000.0,
                estimated_etf_score=round(min(97.0, 74.0 + i_san * 22.0), 1),
                eligibility_status="ELIGIBIL PRIORITAR" if i_san >= 0.50 else "ELIGIBIL COMPLEMENTAR",
            )
        )

    # 4. PNRAS / PNRR C15 (School Dropout Prevention & EduPod Digital Hub)
    if i_edu >= 0.20:
        eligible_eu_funding_lines.append(
            EligibleEuFundingLine(
                name="PNRAS / PNRR C15 — Reducerea Abandonului Școlar & Hub Digital EduPod",
                description="Grant 100% nerambursabil (până la 300.000 EUR) pentru centre digitale containerizate ISO 6346 și programe remediale.",
                programme_key="PNRAS",
                call_code="PNRR-C15-I4-PNRAS-R2",
                managing_authority="Ministerul Educației — UMPFE",
                funding_source="PNRR — Componenta 15 Educație",
                grant_intensity_pct=100.0,
                uat_cofinancing_pct=0.0,
                max_grant_eur=300000.0,
                estimated_etf_score=round(min(97.0, 75.0 + i_edu * 21.0), 1),
                eligibility_status="ELIGIBIL PRIORITAR" if i_edu >= 0.45 else "ELIGIBIL COMPLEMENTAR",
            )
        )

    # 5. Programul Regional 2021-2027 (ADR Nord-Est / Sud-Est)
    eligible_eu_funding_lines.append(
        EligibleEuFundingLine(
            name=f"Programul Regional 2021–2027 ({uat_props['county']}) — Eficiență Energetică & Micro-Rețele",
            description="Finanțare FEDR (98% grant, 2% UAT) pentru infrastructură publică verde-albastră și autonomie energetică locală.",
            programme_key="Programul Regional",
            call_code="PR-2021-2027-P3-ENERGIE",
            managing_authority="ADR Nord-Est / ADR Sud-Est",
            funding_source="FEDR — Prioritatea 3 Tranziție Verde",
            grant_intensity_pct=98.0,
            uat_cofinancing_pct=2.0,
            max_grant_eur=1200000.0,
            estimated_etf_score=round(min(95.0, base_etf - 1.5), 1),
            eligibility_status="ELIGIBIL COMPLEMENTAR",
        )
    )

    eligible_eu_funding_lines.sort(key=lambda f: f.estimated_etf_score, reverse=True)

    justification_text = (
        f"UAT {uat_props['uat_name']} (Județul {uat_props['county']}, SIRUTA {uat_props['siruta']}) "
        f"înregistrează un Indice de Vulnerabilitate Radar (RVI) estimat de {rvi:.1f}/100 "
        f"({uat_props['priority_tier']}), calculat pe baza indicatorilor disponibili în setul de evaluare. "
        f"Acesta indică {i_san*100:.1f}% gospodării cu deficit de canalizare/epurare, "
        f"{i_eng*100:.1f}% deficit energetic off-grid și {i_edu*100:.1f}% risc educațional. "
        "Sursa și data de referință ale acestor indicatori nu sunt documentate în setul curent; "
        "valorile necesită verificare înainte de utilizarea într-o decizie de finanțare. "
        f"Soluția tehnică dimensionată de Ingineri Fără Frontiere România combină sisteme fotovoltaice cu stocare "
        f"LiFePO4 (SR EN 62124), stații de fitodepurare HSSF (NTPA-001/011) și hub-uri digitale EduPod (ISO 6346), "
        f"iar scorul intern de prioritizare ({eligible_eu_funding_lines[0].estimated_etf_score:.1f}/100) "
        "nu reprezintă un punctaj oficial de evaluare ETF sau o confirmare de eligibilitate."
    )
    engineering_justification = EngineeringJustification(text=justification_text)

    return EUProjectDossier(
        uat_profile=uat_profile,
        identified_deficits=identified_deficits,
        recommended_interventions=recommended_interventions,
        eligible_eu_funding_lines=eligible_eu_funding_lines,
        engineering_justification=engineering_justification,
        data_quality=build_uat_data_quality(uat_props, get_data_quality_metadata()),
    )


