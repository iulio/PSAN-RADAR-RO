"""
PSAN Radar — County Reporting & Comparative Analytics Suite
============================================================

Aggregates UAT vulnerability indicators at county level for regional decision support:
- County vulnerability summaries, tier distributions, and average deficit indicators
- Multi-criteria county ranking across all 42 administrative regions
- Streaming CSV exports with UTF-8 BOM for Microsoft Excel / GIS compatibility
- Formal ReportLab County Executive Brief ("Fișă de Diagnoză Județeană & Prioritizare")
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


# =============================================================================
# PYDANTIC SCHEMAS
# =============================================================================

class CountyTopUAT(BaseModel):
    siruta: int
    uat_name: str
    population: Optional[int] = None
    rvi_score: Optional[float] = None
    priority_tier: Optional[str] = None
    sanitation_deficit_pct: Optional[float] = None
    offgrid_pct: Optional[float] = None
    education_risk_pct: Optional[float] = None


class CountySummary(BaseModel):
    county: str
    total_uats: int
    assessed_uats: int
    unassessed_uats: int
    coverage_pct: float
    population_total: Optional[int] = None
    households_total: Optional[int] = None
    avg_rvi_score: Optional[float] = None
    critical_count: int = 0
    high_count: int = 0
    moderate_count: int = 0
    unassessed_count: int = 0
    avg_sanitation_pct: Optional[float] = None
    avg_offgrid_pct: Optional[float] = None
    avg_education_risk_pct: Optional[float] = None
    avg_marginalization: Optional[float] = None
    top_vulnerable_uats: List[CountyTopUAT] = Field(default_factory=list)


class CountiesSummaryResponse(BaseModel):
    total_counties: int
    total_national_uats: int
    total_assessed_uats: int
    national_coverage_pct: float
    counties: List[CountySummary]


# =============================================================================
# AGGREGATION LOGIC
# =============================================================================

def compute_county_summary(county_name: str, county_features: List[Dict[str, Any]]) -> CountySummary:
    """Compute aggregate statistical indicators for a single county."""
    total_uats = len(county_features)
    assessed_props = [
        f.get("properties", {})
        for f in county_features
        if f.get("properties", {}).get("assessment_status") != "UNAVAILABLE"
        and f.get("properties", {}).get("rvi_score") is not None
    ]
    assessed_count = len(assessed_props)
    unassessed_count = total_uats - assessed_count
    coverage_pct = round((assessed_count * 100.0 / total_uats), 1) if total_uats > 0 else 0.0

    # Populations & Households
    pop_values = [p.get("population") for p in assessed_props if p.get("population") is not None]
    pop_total = sum(pop_values) if pop_values else None

    hh_values = [p.get("households_total") for p in assessed_props if p.get("households_total") is not None]
    hh_total = sum(hh_values) if hh_values else None

    # Priority Tier distributions
    critical_count = sum(1 for p in assessed_props if p.get("priority_tier") == "CRITICAL")
    high_count = sum(1 for p in assessed_props if p.get("priority_tier") == "HIGH")
    moderate_count = sum(1 for p in assessed_props if p.get("priority_tier") == "MODERATE")

    # Averages
    rvi_vals = [float(p["rvi_score"]) for p in assessed_props if p.get("rvi_score") is not None]
    avg_rvi = round(sum(rvi_vals) / len(rvi_vals), 2) if rvi_vals else None

    san_vals = [float(p["i_sanitation"]) for p in assessed_props if p.get("i_sanitation") is not None]
    avg_san = round((sum(san_vals) / len(san_vals)) * 100.0, 1) if san_vals else None

    ene_vals = [float(p["i_energy"]) for p in assessed_props if p.get("i_energy") is not None]
    avg_ene = round((sum(ene_vals) / len(ene_vals)) * 100.0, 1) if ene_vals else None

    edu_vals = [float(p["i_education"]) for p in assessed_props if p.get("i_education") is not None]
    avg_edu = round((sum(edu_vals) / len(edu_vals)) * 100.0, 1) if edu_vals else None

    marg_vals = [float(p["i_marginalization"]) for p in assessed_props if p.get("i_marginalization") is not None]
    avg_marg = round(sum(marg_vals) / len(marg_vals), 3) if marg_vals else None

    # Top vulnerable UATs (up to 5, sorted by RVI descending)
    sorted_assessed = sorted(
        assessed_props,
        key=lambda p: float(p.get("rvi_score") or 0.0),
        reverse=True,
    )
    top_uats: List[CountyTopUAT] = []
    for p in sorted_assessed[:5]:
        top_uats.append(
            CountyTopUAT(
                siruta=int(p["siruta"]),
                uat_name=str(p.get("uat_name", f"SIRUTA {p['siruta']}")),
                population=p.get("population"),
                rvi_score=round(float(p["rvi_score"]), 1) if p.get("rvi_score") is not None else None,
                priority_tier=p.get("priority_tier"),
                sanitation_deficit_pct=round(float(p["i_sanitation"]) * 100.0, 1) if p.get("i_sanitation") is not None else None,
                offgrid_pct=round(float(p["i_energy"]) * 100.0, 1) if p.get("i_energy") is not None else None,
                education_risk_pct=round(float(p["i_education"]) * 100.0, 1) if p.get("i_education") is not None else None,
            )
        )

    return CountySummary(
        county=county_name,
        total_uats=total_uats,
        assessed_uats=assessed_count,
        unassessed_uats=unassessed_count,
        coverage_pct=coverage_pct,
        population_total=pop_total,
        households_total=hh_total,
        avg_rvi_score=avg_rvi,
        critical_count=critical_count,
        high_count=high_count,
        moderate_count=moderate_count,
        unassessed_count=unassessed_count,
        avg_sanitation_pct=avg_san,
        avg_offgrid_pct=avg_ene,
        avg_education_risk_pct=avg_edu,
        avg_marginalization=avg_marg,
        top_vulnerable_uats=top_uats,
    )


def compute_all_county_summaries(features: List[Dict[str, Any]]) -> CountiesSummaryResponse:
    """Compute summaries across all counties represented in the national dataset."""
    county_buckets: Dict[str, List[Dict[str, Any]]] = {}
    for feat in features:
        c = str(feat.get("properties", {}).get("county") or "").strip()
        if c:
            county_buckets.setdefault(c, []).append(feat)

    summaries: List[CountySummary] = []
    for c_name in sorted(county_buckets.keys()):
        summaries.append(compute_county_summary(c_name, county_buckets[c_name]))

    total_national_uats = len(features)
    total_assessed_uats = sum(s.assessed_uats for s in summaries)
    national_coverage_pct = (
        round(total_assessed_uats * 100.0 / total_national_uats, 1)
        if total_national_uats > 0
        else 0.0
    )

    return CountiesSummaryResponse(
        total_counties=len(summaries),
        total_national_uats=total_national_uats,
        total_assessed_uats=total_assessed_uats,
        national_coverage_pct=national_coverage_pct,
        counties=summaries,
    )


# =============================================================================
# CSV EXPORT ENGINE
# =============================================================================

def export_uats_to_csv(
    features: List[Dict[str, Any]],
    siruta_index: Optional[Dict[int, Any]] = None,
) -> str:
    """
    Format UAT features into an RFC 4180 CSV with UTF-8 BOM for Microsoft Excel.
    """
    output = io.StringIO()
    # Write UTF-8 BOM
    output.write("\ufeff")

    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    headers = [
        "Cod SIRUTA",
        "Nume UAT",
        "Județ",
        "Populație",
        "Gospodării",
        "Statut Evaluare",
        "Scor RVI",
        "Nivel Prioritate",
        "Deficit Canalizare (%)",
        "Deficit Off-Grid (%)",
        "Risc Educațional (%)",
        "Indice Marginalizare",
        "Sondaje Teren",
        "Verificat Teren",
        "Ultimul Sondaj",
        "Latitudine Centroid",
        "Longitudine Centroid",
    ]
    writer.writerow(headers)

    for feat in features:
        p = feat.get("properties", {})
        siruta = p.get("siruta")

        lat = None
        lon = None
        if siruta_index and siruta in siruta_index:
            lat = round(siruta_index[siruta].get("centroid_lat", 0.0), 6)
            lon = round(siruta_index[siruta].get("centroid_lon", 0.0), 6)
        else:
            geom = feat.get("geometry") or {}
            # Fallback or empty if geometry centroid not precomputed
            lat = ""
            lon = ""

        san_pct = round(float(p["i_sanitation"]) * 100.0, 1) if p.get("i_sanitation") is not None else ""
        ene_pct = round(float(p["i_energy"]) * 100.0, 1) if p.get("i_energy") is not None else ""
        edu_pct = round(float(p["i_education"]) * 100.0, 1) if p.get("i_education") is not None else ""
        marg = round(float(p["i_marginalization"]), 3) if p.get("i_marginalization") is not None else ""
        rvi = round(float(p["rvi_score"]), 2) if p.get("rvi_score") is not None else ""

        writer.writerow([
            siruta,
            p.get("uat_name", ""),
            p.get("county", ""),
            p.get("population", ""),
            p.get("households_total", ""),
            p.get("assessment_status", "UNAVAILABLE"),
            rvi,
            p.get("priority_tier", ""),
            san_pct,
            ene_pct,
            edu_pct,
            marg,
            p.get("field_surveys_count", 0),
            "DA" if p.get("ground_verified") else "NU",
            p.get("last_field_survey", ""),
            lat if lat is not None else "",
            lon if lon is not None else "",
        ])

    return output.getvalue()


# =============================================================================
# COUNTY EXECUTIVE BRIEF PDF GENERATOR (REPORTLAB)
# =============================================================================

EWB_DARK = colors.HexColor("#1e3a5f")
EWB_ACCENT = colors.HexColor("#e67e22")
PAGE_W, PAGE_H = A4
MARGIN = 14 * mm
CONTENT_W = PAGE_W - 2 * MARGIN

S_BANNER = ParagraphStyle("c_banner", fontName="Helvetica-Bold", fontSize=9,
                          leading=12, textColor=colors.white, alignment=TA_CENTER)
S_TITLE = ParagraphStyle("c_title", fontName="Helvetica-Bold", fontSize=13,
                         leading=17, textColor=EWB_DARK, alignment=TA_CENTER, spaceAfter=4)
S_H2 = ParagraphStyle("c_h2", fontName="Helvetica-Bold", fontSize=10.5, leading=13,
                      textColor=EWB_DARK, spaceBefore=8, spaceAfter=4)
S_BODY = ParagraphStyle("c_body", fontName="Helvetica", fontSize=8.5, leading=11.5,
                        alignment=TA_JUSTIFY)
S_CELL = ParagraphStyle("c_cell", fontName="Helvetica", fontSize=8, leading=10)
S_CELL_B = ParagraphStyle("c_cellb", fontName="Helvetica-Bold", fontSize=8,
                          leading=10, textColor=colors.white)
S_CELL_R = ParagraphStyle("c_cellr", fontName="Helvetica", fontSize=8, leading=10, alignment=TA_RIGHT)
S_FOOT = ParagraphStyle("c_foot", fontName="Helvetica-Oblique", fontSize=7,
                        leading=9, textColor=colors.HexColor("#555555"))


def build_county_brief_pdf(
    summary: CountySummary,
    county_features: List[Dict[str, Any]],
) -> io.BytesIO:
    """Generate a formal 2-page County Executive Brief PDF using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
    )

    story = []

    # 1. Header Banner
    banner = Table(
        [[Paragraph("INGINERI FĂRĂ FRONTIERE ROMÂNIA | PSAN RADAR DECISION SUPPORT", S_BANNER)]],
        colWidths=[CONTENT_W],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), EWB_DARK),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(banner)
    story.append(Spacer(1, 3 * mm))

    # Title
    now_str = datetime.now().strftime("%d.%m.%Y")
    title_text = f"FIȘĂ DE DIAGNOZĂ JUDEȚEANĂ ȘI PRIORITIZARE INVESTIȚII RURALE<br/><font color='{EWB_ACCENT.hexval()}'>JUDEȚUL {summary.county.upper()}</font>"
    story.append(Paragraph(title_text, S_TITLE))
    story.append(Spacer(1, 2 * mm))

    # Metadata Strip
    meta_data = [
        [
            Paragraph(f"<b>Data Raportului:</b> {now_str}", S_CELL),
            Paragraph(f"<b>Total UAT-uri:</b> {summary.total_uats}", S_CELL),
            Paragraph(f"<b>UAT-uri Evaluate:</b> {summary.assessed_uats} ({summary.coverage_pct}%)", S_CELL),
            Paragraph(f"<b>Populație Evaluată:</b> {summary.population_total or 'n/d'}", S_CELL),
        ]
    ]
    meta_table = Table(meta_data, colWidths=[CONTENT_W / 4] * 4)
    meta_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, EWB_DARK),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 3 * mm))

    # Section 1: Executive Summary
    rvi_display = f"{summary.avg_rvi_score:.1f}/100" if summary.avg_rvi_score is not None else "Nedisponibil"
    exec_summary_text = (
        f"Prezenta fișă sintetizează deficitul infrastructural și vulnerabilitatea socio-economică pentru "
        f"<b>Județul {summary.county}</b> (acoperire evaluată: {summary.coverage_pct}% din cele {summary.total_uats} UAT-uri). "
        f"În rândul comunităților rurale analizate, scorul mediu RVI este de <b>{rvi_display}</b>, "
        f"cu <b>{summary.critical_count} UAT-uri încadrate la nivel CRITICAL</b> și <b>{summary.high_count} la nivel HIGH</b>. "
        f"Deficitele medii rurale identificate sunt: "
        f"<b>{summary.avg_sanitation_pct or 'n/d'}%</b> gospodării fără canalizare/epurare conformă, "
        f"<b>{summary.avg_offgrid_pct or 'n/d'}%</b> gospodării afectate de sărăcie energetică off-grid, și "
        f"<b>{summary.avg_education_risk_pct or 'n/d'}%</b> risc de părăsire timpurie a școlii. "
        f"Informațiile sunt destinate fundamentării proiectelor finanțate din fonduri nerambursabile (PoIDS, PNRAS, AFM, AFIR, PR)."
    )
    story.append(KeepTogether([
        Paragraph("1. REZUMAT EXECUTIV ȘI PROFILUL DEFICITELOR JUDEȚENE", S_H2),
        Paragraph(exec_summary_text, S_BODY),
    ]))
    story.append(Spacer(1, 3 * mm))

    # Section 2: Deficits & Tier Distribution Table
    headers_sec2 = [
        Paragraph("Indicator Statistic Județean", S_CELL_B),
        Paragraph("Valoare Medie", S_CELL_B),
        Paragraph("UAT-uri Afectate / Acoperire", S_CELL_B),
        Paragraph("Sursă & Calitate Date", S_CELL_B),
    ]
    rows_sec2 = [
        [
            Paragraph("Indicele de Vulnerabilitate Radar (RVI Mediu)", S_CELL),
            Paragraph(rvi_display, S_CELL_R),
            Paragraph(f"{summary.assessed_uats} UAT-uri evaluate", S_CELL),
            Paragraph("Calculat conform metodologiei PSAN", S_CELL),
        ],
        [
            Paragraph("Distribuție UAT Critice (CRITICAL / HIGH)", S_CELL),
            Paragraph(f"{summary.critical_count} CRIT. / {summary.high_count} HIGH", S_CELL_R),
            Paragraph(f"{summary.critical_count + summary.high_count} comune prioritare", S_CELL),
            Paragraph("Prag RVI: CRITICAL ≥75, HIGH ≥50", S_CELL),
        ],
        [
            Paragraph("Deficit Canalizare & Salubritate Rurală", S_CELL),
            Paragraph(f"{summary.avg_sanitation_pct or 'n/d'}%", S_CELL_R),
            Paragraph(f"{summary.assessed_uats} UAT-uri evaluate", S_CELL),
            Paragraph("Estimare regională / Prospețime nedocumentată", S_CELL),
        ],
        [
            Paragraph("Sărăcie Energetică (Gospodării Off-Grid)", S_CELL),
            Paragraph(f"{summary.avg_offgrid_pct or 'n/d'}%", S_CELL_R),
            Paragraph(f"{summary.assessed_uats} UAT-uri evaluate", S_CELL),
            Paragraph("Estimare regională / Prospețime nedocumentată", S_CELL),
        ],
        [
            Paragraph("Risc Educațional & Abandon Școlar", S_CELL),
            Paragraph(f"{summary.avg_education_risk_pct or 'n/d'}%", S_CELL_R),
            Paragraph(f"{summary.assessed_uats} UAT-uri evaluate", S_CELL),
            Paragraph("Estimare regională / Prospețime nedocumentată", S_CELL),
        ],
    ]
    tbl_sec2 = Table([headers_sec2] + rows_sec2, colWidths=[CONTENT_W * 0.38, CONTENT_W * 0.18, CONTENT_W * 0.22, CONTENT_W * 0.22])
    tbl_sec2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), EWB_DARK),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(KeepTogether([
        Paragraph("2. MATRICEA INDICATORILOR STATISTICI LA NIVEL JUDEȚEAN", S_H2),
        tbl_sec2,
    ]))
    story.append(Spacer(1, 3 * mm))

    # Section 3: Top Priority UATs
    headers_sec3 = [
        Paragraph("Comună / UAT", S_CELL_B),
        Paragraph("SIRUTA", S_CELL_B),
        Paragraph("Scor RVI", S_CELL_B),
        Paragraph("Prioritate", S_CELL_B),
        Paragraph("Apă/Canal", S_CELL_B),
        Paragraph("Off-Grid", S_CELL_B),
        Paragraph("Educație", S_CELL_B),
    ]
    rows_sec3 = []
    if summary.top_vulnerable_uats:
        for u in summary.top_vulnerable_uats:
            rows_sec3.append([
                Paragraph(escape(u.uat_name), S_CELL),
                Paragraph(str(u.siruta), S_CELL),
                Paragraph(f"{u.rvi_score:.1f}" if u.rvi_score is not None else "n/d", S_CELL_R),
                Paragraph(escape(u.priority_tier or "n/d"), S_CELL),
                Paragraph(f"{u.sanitation_deficit_pct:.1f}%" if u.sanitation_deficit_pct is not None else "n/d", S_CELL_R),
                Paragraph(f"{u.offgrid_pct:.1f}%" if u.offgrid_pct is not None else "n/d", S_CELL_R),
                Paragraph(f"{u.education_risk_pct:.1f}%" if u.education_risk_pct is not None else "n/d", S_CELL_R),
            ])
    else:
        rows_sec3.append([
            Paragraph("Nu există UAT-uri evaluate disponibile pentru acest județ.", S_CELL),
            Paragraph("-", S_CELL),
            Paragraph("-", S_CELL),
            Paragraph("-", S_CELL),
            Paragraph("-", S_CELL),
            Paragraph("-", S_CELL),
            Paragraph("-", S_CELL),
        ])

    tbl_sec3 = Table(
        [headers_sec3] + rows_sec3,
        colWidths=[CONTENT_W * 0.28, CONTENT_W * 0.12, CONTENT_W * 0.12, CONTENT_W * 0.16, CONTENT_W * 0.11, CONTENT_W * 0.11, CONTENT_W * 0.10],
    )
    tbl_sec3.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), EWB_ACCENT),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(KeepTogether([
        Paragraph("3. CLASAMENTUL COMUNITĂȚILOR RURALE PRIORITARE", S_H2),
        tbl_sec3,
    ]))
    story.append(Spacer(1, 3 * mm))

    # Section 4: Recommended EU Funding & Technical Roadmap
    roadmap_headers = [
        Paragraph("Program de Finanțare UE / Național", S_CELL_B),
        Paragraph("Tip Apel & Soluție Tehnică Recomandată", S_CELL_B),
        Paragraph("Intensitate Grant", S_CELL_B),
        Paragraph("Impact Județean Vizat", S_CELL_B),
    ]
    roadmap_rows = [
        [
            Paragraph("<b>PoIDS 2021-2027</b><br/>Dezvoltare Locală Rurală", S_CELL),
            Paragraph("Infrastructură integrată: micro-rețele fotovoltaice, fitodepurare, centre comunitare", S_CELL),
            Paragraph("98% Grant / 2% UAT", S_CELL),
            Paragraph("Comunitățile CRITICAL / HIGH cu marginalizare ridicată", S_CELL),
        ],
        [
            Paragraph("<b>Fondul pentru Modernizare</b><br/>Tranziție Justă & Off-Grid", S_CELL),
            Paragraph("Instalații fotovoltaice 3-5 kWp cu stocare LiFePO4 (SR EN 62124)", S_CELL),
            Paragraph("100% Nerambursabil", S_CELL),
            Paragraph(f"Electrificarea gospodăriilor izolate ({summary.avg_offgrid_pct or 'n/d'}% deficit)", S_CELL),
        ],
        [
            Paragraph("<b>AFIR — Sub-măsura DR-27</b><br/>Canalizare & Epurare Mică", S_CELL),
            Paragraph("Stații descentralizate de fitodepurare HSSF (NTPA-001/011, sub 2.000 l.e.)", S_CELL),
            Paragraph("95% Grant / 5% UAT", S_CELL),
            Paragraph("Epurare ecologică fără rețea centralizată costisitoare", S_CELL),
        ],
        [
            Paragraph("<b>PNRAS — PNRR C15</b><br/>Educație & Hub Digital", S_CELL),
            Paragraph("Centre containerizate EduPod ISO 6346 cu independență solară", S_CELL),
            Paragraph("100% Nerambursabil", S_CELL),
            Paragraph("Prevenirea abandonului în școlile de grad de risc ridicat", S_CELL),
        ],
    ]
    tbl_roadmap = Table([roadmap_headers] + roadmap_rows, colWidths=[CONTENT_W * 0.26, CONTENT_W * 0.38, CONTENT_W * 0.16, CONTENT_W * 0.20])
    tbl_roadmap.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), EWB_DARK),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(KeepTogether([
        Paragraph("4. GHIDUL DE FINANȚARE ȘI ALINIEREA STRATEGICĂ A PROIECTELOR", S_H2),
        tbl_roadmap,
    ]))
    story.append(Spacer(1, 3 * mm))

    # Footnote Disclaimer
    disclaimer = Paragraph(
        "<b>Notă metodologică & integritatea datelor:</b> Prezentul document este emis ca instrument tehnic de lucru pentru decizie "
        "și asistență tehnică premergătoare depunerii cererilor de finanțare. Datele nesondate în teren sunt marcate ca estimări. "
        "Incertitudinea statistică nu este cuantificată oficial în setul de evaluare. Se recomandă validare prin audit de teren "
        "înainte de angajarea cheltuielilor eligibile.",
        S_FOOT,
    )
    story.append(disclaimer)

    doc.build(story)
    buf.seek(0)
    return buf
