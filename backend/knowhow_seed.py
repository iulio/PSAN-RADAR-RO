"""
PSAN Radar & EWB-RO Command Center — Seed Knowledge Base & Pilot Initiatives
=============================================================================

Authoritative technical standards, Romanian regulatory templates (Legea 50/1991,
NTPA-001/011, SR EN 62124, ISO 6346), and initial EWB-RO project pipeline records.
"""

from __future__ import annotations

from typing import Any, Dict, List

# =============================================================================
# INITIAL KNOW-HOW & STANDARDS ARTICLES
# =============================================================================

INITIAL_KNOWHOW_ARTICLES: List[Dict[str, Any]] = [
    {
        "article_id": "KH-SOLAR-001",
        "category": "SOLAR_BESS",
        "title": "SR EN 62124 & I7/2011 — Dimensionarea Sistemelor PV Off-Grid și Baterii LiFePO4",
        "normative_ref": "SR EN 62124:2005, SR EN IEC 61724, I7/2011, NP-099",
        "summary": (
            "Ghid ingineresc complet pentru dimensionarea sistemelor fotovoltaice autonome "
            "cu stocare electrochimică LiFePO4 în România: curbe de radiație solară iarna "
            "(1.6–2.1 PSH în decembrie), pragul de siguranță DoD 80%, coeficient de deratare termică "
            "(-0.4%/°C peste 25°C STC), dimensionare invertoare cu suprasarcină de pornire 2.5x și "
            "cerințe PRAM pentru priza de pământ (Rp <= 4 Ohmi)."
        ),
        "author": "Comisia Tehnică Energie — Ingineri Fără Frontiere România",
        "content_markdown": """# Dimensionarea Sistemelor Fotovoltaice Autonome (Off-Grid) și Baterii LiFePO4

Conform **SR EN 62124** (*Sisteme fotovoltaice de producere a energiei. Verificarea funcționării sistemelor autonome*) și normativului românesc **I7/2011** (*Normativ pentru proiectarea, execuția și exploatarea instalațiilor electrice aferente clădirilor*).

---

## 1. Radiația Solară de Iarnă (December Peak Sun Hours - PSH)
În România, dimensionarea generatoarelor fotovoltaice off-grid trebuie realizată pentru luna cea mai defavorabilă (**decembrie**):

| Zonă / Județ | PSH Decembrie (h/zi) | Radiație Orizontală (kWh/m²/lună) | Înclinație Optimă Iarnă |
| :--- | :---: | :---: | :---: |
| **Constanța / Tulcea** | 2.10 | 65.1 | 55° – 60° |
| **Galați / Brăila / Vrancea** | 1.95 | 60.5 | 55° – 60° |
| **Bacău / Neamț / Vaslui** | 1.70 | 52.7 | 55° – 60° |
| **Iași / Suceava / Botoșani** | 1.60 | 49.6 | 60° |

### Formula de Calcul a Puterii PV ($P_{pv}$ [kWp])
$$P_{pv} = \\frac{E_{zilnic} \\cdot S_f}{PSH_{iarna} \\cdot \\eta_{sistem}}$$
Unde:
- $E_{zilnic}$: consum zilnic proiectat (uzual $3.0 - 5.0\\text{ kWh/zi}$ pentru o gospodărie rurală izolată)
- $S_f$: factor de securitate (recomandat $1.20 - 1.25$ pentru acoperirea zilelor parțial noroase)
- $\\eta_{sistem}$: randament global (pierderi cabluri DC/AC, MPPT și invertor, tipic $0.78 - 0.82$)

---

## 2. Dimensionarea Băncii de Baterii LiFePO4 (Litiu-Fier-Fosfat)
Tehnologia LiFePO4 este obligatorie pentru proiectele umanitare EWB-RO datorită duratei de viață (>6.000 cicluri la 80% DoD) și absenței riscului de explozie termică (spre deosebire de NMC sau bateriile cu plumb deschise):

$$C_{batt} [\\text{kWh}] = \\frac{E_{zilnic} \\cdot N_{autonomie}}{DoD_{max} \\cdot \\eta_{batt}}$$
- $N_{autonomie}$: $1.5 - 2.0\\text{ zile}$ de autonomie fără aport solar
- $DoD_{max}$: maxim $0.80$ (80% adâncime de descărcare pentru protejarea celulelor prismatică)
- $\\eta_{batt}$: randament ciclu coulombian ($0.95$)

---

## 3. Protecții Electrice și Verificări PRAM (I7/2011)
1. **Descărcătoare de Supratensiune (SPD)**: Tip 1+2 pe partea de DC (1000V DC) montate în tabloul de string, și Tip 2 pe ieșirea AC a invertorului.
2. **Siguranțe fuzibile gPV**: $1000\\text{V DC}$, calibru $1.25 \\times I_{sc}$ pe fiecare șir de panouri.
3. **Priză de Pământ**: Rezistența de dispersie $R_p \\le 4.0\\,\\Omega$ (măsurată PRAM cu electrozi suplimentari la 20m/40m). Raportul PRAM se semnează obligatoriu de un inginer autorizat **ANRE grad IIA/IIB**.
""",
    },
    {
        "article_id": "KH-WATER-002",
        "category": "WATER_SANITATION",
        "title": "NTPA-001 & NTPA-011 — Proiectarea Stațiilor Descentralizate de Fitodepurare (HSSF Wetlands)",
        "normative_ref": "HG 188/2002 modificată prin HG 352/2005 (NTPA-001/011), SR EN 12255",
        "summary": (
            "Breviar de calcul hidrotehnic pentru sisteme ecologice de epurare pasivă fără consum "
            "de energie electrică: decantor primar septic / rezervor Imhoff bicameral (NTPA-011), "
            "bazin cu curgere suborizontală (HSSF) cu macrofite Phragmites australis, strat de pietriș "
            "spălat de râu 10-20mm și barieră de protecție la îngheț (15 cm surcharge)."
        ),
        "author": "Dr. Ing. Elena Dobrescu & Departamentul Apă-Canal EWB-RO",
        "content_markdown": """# Stații Descentralizate de Fitodepurare cu Curgere Suborizontală (HSSF)

Conform **HG 188/2002** (*Norme tehnice privind descărcarea apelor uzate în rețelele de canalizare și receptori naturali - NTPA-001/011*).

---

## 1. Schema Tehnologică EWB-RO
Sistemul funcționează complet gravitațional, fără pompe sau reactivi chimici:
$$\\text{Ape uzate menajere} \\longrightarrow \\text{Decantor Imhoff (Primar)} \\longrightarrow \\text{Cămin Distribuție} \\longrightarrow \\text{Bazin HSSF cu Stuf} \\longrightarrow \\text{Cămin Control NTPA-001} \\longrightarrow \\text{Emisar/Infiltrare}$$

---

## 2. Decantorul Imhoff (Epurare Mecanică Primară)
Volumul util total ($V_{imhoff}$) se dimensionează pentru retenția mecanică a materiilor grosiere (reducere CBO5 cu 30–35% și materii în suspensie cu 50–60%):
$$V_{imhoff} [\\text{m}^3] = \\left( \\frac{Q_{zi} \\cdot t_{decantare}}{24} + PE \\cdot V_{namol} \\right) \\times 1.20$$
- $t_{decantare}$: $2.0 - 2.5\\text{ ore}$ la debitul de vârf orar
- $V_{namol}$: $0.07\\text{ m}^3/PE$ (spațiu de digestie anaerobă a nămolului pentru vidanjare la 12-18 luni)

---

## 3. Bazinul de Fitodepurare HSSF (Subsurface Flow)
Suprafața necesară ($A_h$) se calculează pe baza modelului cinetic de prim ordin Reed-Kickuth la temperatura apei de iarnă ($T = 6^\\circ\\text{C}$):

$$A_h [\\text{m}^2] = \\frac{Q_d \\cdot (\\ln C_i - \\ln C_e)}{K_T \\cdot d \\cdot \\eta}$$
Unde:
- $Q_d$: debit zilnic de apă uzată ($100 - 120\\text{ L/om/zi} \\times PE$)
- $C_i$: concentrație CBO5 la intrarea în mlaștină (după Imhoff $\\approx 210\\text{ mg/L}$)
- $C_e$: concentrație CBO5 impusă de **NTPA-001** la evacuare ($\\le 25\\text{ mg/L}$)
- $K_T = K_{20} \\cdot (1.06)^{T - 20}$: constanta cinetică corectată termic ($K_{20} = 1.10\\text{ zi}^{-1}$)
- $d$: adâncimea utilă a mediului filtrant ($0.60\\text{ m}$)
- $\\eta$: porozitatea pietrișului spălat 10–20 mm ($0.38 - 0.40$)

### Standard de Execuție:
1. **Impermeabilizare**: Geomembrană HDPE 1.5 mm termosudată cu dublă cusătură și testată pneumatic, protejată inferior și superior cu geotextil nețesut de $400\\text{ g/m}^2$.
2. **Macrofite**: *Phragmites australis* (stuf comun) sau *Typha latifolia* (papură) plantate la o densitate de **4 rizomi/m²**.
3. **Strat de Gardă Anti-Îngheț**: $15\\text{ cm}$ pietriș uscat deasupra nivelului piezometric al apei.
""",
    },
    {
        "article_id": "KH-EDUPOD-003",
        "category": "EDUPOD_MODULAR",
        "title": "ISO 6346 & NP 074 — Conversia Containerelor Maritime în Hub-uri EduPod NZEB",
        "normative_ref": "ISO 6346, NP 074, C107, Normativul P118/1999 (Securitate la Incendiu)",
        "summary": (
            "Manual tehnic de conversie a containerelor intermodale 20ft / 40ft High-Cube în centre "
            "digitale educaționale autonome NZEB (Nearly Zero-Energy Building): rigidizare structurală, "
            "termoizolație continuă cu vată bazaltică (R >= 4.5 m2K/W conform C107), recuperator de căldură HRV, "
            "climatizare pompă de căldură split și terminal de date Starlink Pro."
        ),
        "author": "Ing. Radu Sava & Echipa Arhitectură Modulară EWB-RO",
        "content_markdown": """# Conversia Containerelor Maritime în Hub-uri Educaționale EduPod

Conform standardului internațional **ISO 6346** și normativelor românești de proiectare modulară **NP 074** și performanță termică **C107**.

---

## 1. Structura și Pregătirea Cutiei Corten
- Se utilizează exclusiv containere **High-Cube (2.89 m înălțime exterioară)** fabricate din oțel Corten-A (rezistent la coroziune atmosferică).
- Golurile pentru ferestre și uși se rigidizează cu țeavă rectangulară din oțel structural ($80 \\times 40 \\times 3\\text{ mm}$) sudată perimetral continuu.
- Pardoseala originală din placaj marin se tratează antifungic și se etanșează cu barieră de vapori aluminizată.

---

## 2. Termoizolația Anvelopei și Standardul NZEB
Pentru a garanta un microclimat optim atât la $-20^\\circ\\text{C}$ iarna cât și la $+38^\\circ\\text{C}$ vara:
- **Pereți perimetrali**: Structură de gips-carton ignifug (Tip F) pe profile CW/UW 100, umplută cu $100\\text{ mm}$ vată minerală bazaltică ($\\\\lambda = 0.035\\text{ W/mK}$, clasă combustibilitate A1).
- **Plafon / Acoperiș**: $150\\text{ mm}$ vată bazaltică cu barieră inteligentă de vapori + acoperiș secundar ventilat din tablă fălțuită (pentru umbrire pasivă a containerului).
- **Pardoseală**: $80\\text{ mm}$ polistiren extrudat XPS de înaltă densitate ($300\\text{ kPa}$) + OSB3 $18\\text{ mm}$ + parchet trafic intens clasa 33.

---

## 3. Instalații Interioare și Comunicații Satelitare
1. **Calitatea Aerului**: Recuperator descentralizat de căldură (HRV) cu randament $\\ge 85\\%$ și debit de $150\\text{ m}^3/\\text{h}$, menținând $CO_2 < 800\\text{ ppm}$ în sala de clasă.
2. **Climatizare**: Pompă de căldură aer-aer inverter $3.5\\text{ kW}$ ($SCOP \\ge 4.6$, $A+++$).
3. **Infrastructură IT**: Rack $12\\text{U}$ securizat, Switch Gigabit PoE+, router cu firewall industrial, access point Wi-Fi 6 de tavan și antenă satelitară **Starlink Pro** alimentată direct pe circuitul BESS dedicat.
""",
    },
    {
        "article_id": "KH-LEGAL-004",
        "category": "LEGAL_PERMITTING",
        "title": "Legea 50/1991 Art. 11(m) — Procedura de Exceptare AC & Model Notificare Primărie",
        "normative_ref": "Legea nr. 50/1991 Art. 11 alin. 1 lit. m (republicată cu modificările Legii 166/2023)",
        "summary": (
            "Ghid juridic și administrativ pas-cu-pas pentru montarea sistemelor fotovoltaice off-grid "
            "fără autorizație de construire (AC) și fără certificat de urbanism (CU): temei legal, "
            "condiții tehnice de amplasare și model oficial de Notificare către autoritatea publică locală."
        ),
        "author": "Departamentul Juridic & Relații Publice EWB-RO",
        "content_markdown": """# Exceptarea de la Autorizația de Construire pentru Sisteme Solare

Conform **Legii nr. 50/1991** privind autorizarea executării lucrărilor de construcții (Art. 11 alin. 1 lit. m):

> *„Se pot executa fără autorizație de construire lucrări de montare a sistemelor fotovoltaice pentru producerea de energie electrică de către prosumatori sau în regim autonom (off-grid), pe acoperișul clădirilor sau la sol pe terenul aflat în proprietate / folosință, cu condiția notificării prealabile a autorității administrației publice locale.”*

---

## MODEL DE NOTIFICARE PREALABILĂ CĂTRE PRIMĂRIE

```text
CĂTRE: PRIMĂRIA COMUNEI [NUME_UAT] — BIROUL URBANISM ȘI AMENAJAREA TERITORIULUI

Subscrisa, ASOCIAȚIA INGINERI FĂRĂ FRONTIERE ROMÂNIA (EWB ROMÂNIA),
Cu sediul în: [Adresă], CIF: [CIF], reprezentată legal prin [Nume Președinte],
În parteneriat cu beneficiarul [Nume Proprietar / Instituție], domiciliat în UAT [Comuna], sat [Sat], nr. [Nr],

NOTIFICARE PREALABILĂ
Privind montarea unui sistem fotovoltaic autonom (off-grid) fără autorizație de construire
în conformitate cu prevederile art. 11 alin. (1) lit. m) din Legea nr. 50/1991 republicată

Vă aducem la cunoștință că, începând cu data de [Data_Începere], pe imobilul situat în:
- Județul: [Județ]
- Comuna: [Comuna], Satul: [Sat], Nr. [Nr], Nr. Cadastral / CF: [Număr_CF]

Se vor executa lucrări de montare a unui sistem fotovoltaic off-grid compus din:
1. Generator fotovoltaic: [X] panouri solare monocristaline (putere instalată [X.X] kWp)
   - Amplasare: [pe acoperișul locuinței / la sol pe structură de susținere balastată]
2. Sistem de stocare energie: baterie LiFePO4 de [X.X] kWh (tensiune de operare 48V DC)
3. Invertor hibrid sinusoidal pur [X.X] kVA cu protecții integrate

Lucrările se execută sub îndrumarea tehnică a inginerilor voluntari autorizați ANRE, cu respectarea strictă a normativului I7/2011 și a reglementărilor de securitate la incendiu. Instalația este destinată exclusiv consumului propriu, nefiind racordată la Sistemul Electroenergetic Național (SEN).

Anexăm prezentei:
- Schema monofilă a instalației fotovoltaice off-grid
- Acordul scris al deținătorului imobilului
- Copia legitimației inginerului autorizat ANRE

Data: [Data]
Semnătura și ștampila:
Ingineri Fără Frontiere România
```
""",
    },
    {
        "article_id": "KH-LEGAL-005",
        "category": "LEGAL_PERMITTING",
        "title": "Model Acord de Parteneriat UAT — Asociația EWB România pentru Fonduri UE",
        "normative_ref": "Codul Administrativ (OUG 57/2019), Ghidul Solicitantului MySMIS 2021-2027",
        "summary": (
            "Model juridic complet de Acord de Parteneriat între Consiliul Local / Primăria UAT "
            "și Asociația Ingineri Fără Frontiere România pentru depunerea cererilor de finanțare "
            "PoIDS, Fondul pentru Modernizare, AFM și PNRAS."
        ),
        "author": "Departamentul Juridic EWB-RO",
        "content_markdown": """# Model Acord de Parteneriat Instituțional UAT — EWB România

Acordul reglementează cooperarea non-profit pentru pregătirea documentațiilor tehnice, atragerea granturilor nerambursabile și asistența la punerea în funcțiune a infrastructurii rurale:

- **Partener 1 (Lider de Proiect)**: UAT Comuna [Nume UAT]
- **Partener 2 (Partener Tehnic)**: Asociația Ingineri Fără Frontiere România (EWB România)

### Clauze Principale:
1. **Gratuitatea Asistenței Tehnice**: EWB România asigură voluntar auditul de teren, dimensionarea devizului BOM și formularele DNSH fără onorarii din bugetul local al comunei.
2. **Proprietatea Publică**: Echipamentele achiziționate din grantul UE rămân în proprietatea publică a comunei sau în folosința gratuită a familiilor vulnerabile asistate.
3. **Mentenanță și Telemetrie**: UAT-ul asigură paza bunurilor și desemnează un tehnician local instruit de EWB România, iar EWB România menține gratuit nodurile de telemetrie IoT.
""",
    },
]


# =============================================================================
# INITIAL EWB-RO SOCIAL PROJECTS PIPELINE (REAL ROMANIAN UATS)
# =============================================================================

INITIAL_EWB_PROJECTS: List[Dict[str, Any]] = [
    {
        "project_id": "PRJ-RO-2025-001",
        "title": "Electrificare Solară Off-Grid pentru Comunitatea Izolată Pungești",
        "siruta": 165620,
        "uat_name": "Pungești",
        "county": "Vaslui",
        "stage": "FUNDING_CSR",
        "intervention_type": "OFFGRID_PV",
        "priority_tier": "HIGH",
        "project_lead": "Ing. Andrei Munteanu (ANRE IIB)",
        "lead_phone": "+40 742 110 201",
        "partner_entity": "Primăria Comunei Pungești & Școala Gimnazială Pungești",
        "target_households": 24,
        "target_pe": 0,
        "target_students": 45,
        "estimated_capex_eur": 48600.0,
        "csr_funded_eur": 8593.83,
        "grant_requested_eur": 40000.0,
        "notes": "Audit de teren PWA finalizat. Dosar pregătit pentru Fondul pentru Modernizare / AFM.",
    },
    {
        "project_id": "PRJ-RO-2025-002",
        "title": "Stație de Fitodepurare Ecologică HSSF pentru Delta Dunării (Ceatalchioi)",
        "siruta": 160065,
        "uat_name": "Ceatalchioi",
        "county": "Tulcea",
        "stage": "ENGINEERING_BOM",
        "intervention_type": "SANITATION",
        "priority_tier": "CRITICAL",
        "project_lead": "Dr. Ing. Elena Dobrescu (Hidrotehnică)",
        "lead_phone": "+40 723 445 890",
        "partner_entity": "Consiliul Local Ceatalchioi & Administrația Biosferei Delta Dunării",
        "target_households": 60,
        "target_pe": 280,
        "target_students": 0,
        "estimated_capex_eur": 84200.0,
        "csr_funded_eur": 10250.0,
        "grant_requested_eur": 73950.0,
        "notes": "Studiu topografic avizat. Se pregătește notificarea către Apele Române și Parcul Biosferei.",
    },
    {
        "project_id": "PRJ-RO-2025-003",
        "title": "Hub Comunitar EduPod Digital & Rețea Micro-Solară Chiojdeni",
        "siruta": 175518,
        "uat_name": "Chiojdeni",
        "county": "Vrancea",
        "stage": "OPERATIONS_IOT",
        "intervention_type": "INTEGRATED",
        "priority_tier": "MODERATE",
        "project_lead": "Ing. Radu Sava (IoT & Smart Energy)",
        "lead_phone": "+40 751 309 112",
        "partner_entity": "Primăria Chiojdeni & Liceul Tehnologic",
        "target_households": 18,
        "target_pe": 120,
        "target_students": 32,
        "estimated_capex_eur": 62500.0,
        "csr_funded_eur": 16270.0,
        "grant_requested_eur": 46230.0,
        "notes": "Centru operațional. 2 noduri de telemetrie live LoRaWAN active în platforma PSAN Radar.",
    },
    {
        "project_id": "PRJ-RO-2025-004",
        "title": "Centru Modular EduPod NZEB și Asistență Școlară Maliuc",
        "siruta": 160788,
        "uat_name": "Maliuc",
        "county": "Tulcea",
        "stage": "FIELD_SURVEY",
        "intervention_type": "EDUCATION",
        "priority_tier": "HIGH",
        "project_lead": "Ing. Mihai Toma (SCADA / EduPod)",
        "lead_phone": "+40 730 998 114",
        "partner_entity": "Școala Generală Maliuc",
        "target_households": 0,
        "target_pe": 0,
        "target_students": 28,
        "estimated_capex_eur": 38400.0,
        "csr_funded_eur": 7680.0,
        "grant_requested_eur": 30720.0,
        "notes": "S-a inițiat fișa de audit PWA cu voluntarii EWB Filiala Galați-Tulcea.",
    },
]


# =============================================================================
# INITIAL EWB-RO GRANT APPLICATIONS
# =============================================================================

INITIAL_EWB_GRANTS: List[Dict[str, Any]] = [
    {
        "grant_id": "GRT-POIDS-2025-01",
        "project_id": "PRJ-RO-2025-003",
        "programme_key": "PoIDS",
        "call_code": "PEO/PoIDS/P02/FSE+/FEDR/2025",
        "managing_authority": "MIPE — Autoritatea de Management PoIDS",
        "status": "CONTRACTED",
        "grant_amount_eur": 45300.0,
        "uat_cofinancing_eur": 930.0,
        "csr_matching_eur": 16270.0,
        "etf_score": 92.5,
        "submission_deadline": "2025-03-31",
        "mysmis_code": "SMIS-319201",
    },
    {
        "grant_id": "GRT-AFM-2025-02",
        "project_id": "PRJ-RO-2025-001",
        "programme_key": "Fondul pentru Modernizare",
        "call_code": "FM-AFM-OFFGRID-I7-2025",
        "managing_authority": "Ministerul Energiei & AFM",
        "status": "SUBMITTED",
        "grant_amount_eur": 40000.0,
        "uat_cofinancing_eur": 0.0,
        "csr_matching_eur": 8593.83,
        "etf_score": 88.0,
        "submission_deadline": "2025-05-15",
        "mysmis_code": "FM-PUNGESTI-001",
    },
    {
        "grant_id": "GRT-AFIR-2025-03",
        "project_id": "PRJ-RO-2025-002",
        "programme_key": "AFIR Fitodepurare",
        "call_code": "AFIR-DR27-PNRR-C1-APA",
        "managing_authority": "AFIR & MMAP",
        "status": "DRAFTING",
        "grant_amount_eur": 73950.0,
        "uat_cofinancing_eur": 3890.0,
        "csr_matching_eur": 10250.0,
        "etf_score": 89.5,
        "submission_deadline": "2025-06-30",
        "mysmis_code": "AFIR-DR27-CEATAL-25",
    },
]
