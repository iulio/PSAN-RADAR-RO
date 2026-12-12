import React, { useEffect, useMemo, useState } from 'react'
import {
  Radar, Filter, FileDown, Sparkles, Droplets, Zap, GraduationCap,
  AlertTriangle, Loader2, X, ClipboardCheck, Calculator, Scale,
  Users, PackageCheck, CheckCircle2, MapPin, ShieldCheck, Layers,
  Plus, Trash2, Truck, RotateCcw, FolderGit2, Euro, BookOpen, Radio,
  BarChart3, FileSpreadsheet, Flame, Copy, Check
} from 'lucide-react'
import FieldSurveyPWA from './components/FieldSurveyPWA'
import AssessmentAnalytics from './components/AssessmentAnalytics'
import { authRequest } from './lib/auth'
import LiveTelemetryWidget from './components/LiveTelemetryWidget'
import ProjectsPipelineView from './components/ProjectsPipelineView'
import FundingHubView from './components/FundingHubView'
import KnowHowLibraryView from './components/KnowHowLibraryView'
import TelemetryCockpitView from './components/TelemetryCockpitView'
import UatMap from './components/UatMap'
import CountyReportingDrawer from './components/CountyReportingDrawer'


const CSR_CATEGORIES = [
  { value: 'SOLAR_PV', label: 'Panouri Fotovoltaice 450Wp Tier-1', unit: 'pcs', defaultPrice: 185 },
  { value: 'BATTERY_STORAGE', label: 'Stocare Baterii LiFePO4 (kWh)', unit: 'kWh', defaultPrice: 420 },
  { value: 'HDPE_GEOMEMBRANE', label: 'Geomembrană HDPE 1.5mm + Geotextil', unit: 'm2', defaultPrice: 12.5 },
  { value: 'PVC_PIPING', label: 'Tubulatură PVC-KG SN4 DN110/DN160', unit: 'm', defaultPrice: 22 },
  { value: 'GRAVEL_AGGREGATE', label: 'Pietriș Spălat 10-20mm & 40-80mm', unit: 'm3', defaultPrice: 37.5 },
  { value: 'IMHOFF_TANK', label: 'Decantor Primar Imhoff Prefabricat', unit: 'm3', defaultPrice: 420 },
  { value: 'ISO_CONTAINER', label: 'Container Maritim 20ft High-Cube ISO 6346', unit: 'pcs', defaultPrice: 4200 },
  { value: 'IT_EDUPOD', label: 'Stație Studiu Digitală EduPod Completă', unit: 'pcs', defaultPrice: 650 },
]

const ROMANIAN_DEPOT_CITIES = [
  'Iași', 'Bacău', 'Galați', 'Brăila', 'Focșani', 'Vaslui', 'Bârlad',
  'Botoșani', 'Suceava', 'Piatra Neamț', 'Roman', 'Tulcea', 'Constanța',
  'București', 'Buzău', 'Ploiești', 'Brașov', 'Cluj-Napoca', 'Timișoara',
  'Craiova', 'Sibiu', 'Oradea', 'Slobozia', 'Călărași'
]

// ============================================================================
// TACTICAL DESIGN SYSTEM & HELPERS
// ============================================================================

const TIER_STYLES = {
  CRITICAL: { fill: '#ef4444', border: '#dc2626', badge: 'bg-red-600', label: 'CRITICAL' },
  HIGH: { fill: '#f97316', border: '#ea580c', badge: 'bg-orange-600', label: 'HIGH' },
  MODERATE: { fill: '#eab308', border: '#ca8a04', badge: 'bg-yellow-600', label: 'MODERATE' },
}

const BASEMAPS = {
  dark: {
    label: 'Dark Matter',
    attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
  },
  positron: {
    label: 'Positron Light',
    attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
  },
  satellite: {
    label: 'Satellite',
    attribution: '&copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics',
  },
}

const FUNDING_PROGRAMME_LINKS = {
  PoIDS: { label: 'Official PoIDS programme information', href: 'https://mfe.gov.ro/poids/' },
  'Fondul pentru Modernizare': {
    label: 'Official Modernisation Fund information',
    href: 'https://energie.gov.ro/fondul-pentru-modernizare/',
  },
  'Fondul pentru Modernizare - Geotermie': {
    label: 'Ghid Solicitant Fondul pentru Modernizare — Geotermie',
    href: 'https://energie.gov.ro/fondul-pentru-modernizare/',
  },
  'AFIR Fitodepurare': { label: 'Official AFIR funding information', href: 'https://www.afir.ro/' },
  PNRAS: { label: 'Official PNRAS programme information', href: 'https://www.edu.ro/PNRAS' },
  'Programul Regional': { label: 'Official Regional Programmes information', href: 'https://mfe.gov.ro/programe/' },
  'Programul Regional - Geotermie': {
    label: 'Ghid Solicitant Programul Regional — Energie Termică Durabilă',
    href: 'https://mfe.gov.ro/programe/',
  },
}

const tierStyle = (tier) => TIER_STYLES[tier] || TIER_STYLES.MODERATE

function pct(x) {
  return `${(x * 100).toFixed(1)}%`
}

function eur(val) {
  return `${Number(val || 0).toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} EUR`
}

// ============================================================================
// UI SUB-COMPONENTS
// ============================================================================

function StatCard({ icon: Icon, label, value, tone }) {
  return (
    <div className="stat-card flex items-center gap-3 rounded-lg bg-slate-800/90 p-3 border border-slate-700/60">
      <div className={`rounded-md p-2 ${tone}`}>
        <Icon size={18} className="text-white" />
      </div>
      <div className="flex-1">
        <div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
        <div className="text-lg font-semibold text-white">{value}</div>
      </div>
    </div>
  )
}

const FRESHNESS_LABELS = {
  current: 'Actualizată conform pragului definit',
  stale: 'Depășește pragul de prospețime',
  unknown: 'Necunoscută — data sursei nu este documentată',
  unavailable: 'Indisponibilă',
}

const VALUE_STATUS_LABELS = {
  estimated: 'Estimare regională',
  field_verified: 'Verificat prin date de teren',
  unavailable: 'Valoare indisponibilă',
  unknown: 'Calitatea nu este cunoscută',
}

const ASSESSMENT_STATUS_LABELS = {
  UNAVAILABLE: 'Indisponibilă',
  ESTIMATED: 'Estimare regională',
  GROUND_VERIFIED: 'Verificare prin date de teren',
}

function DataTrustPanel({ dataQuality }) {
  const metrics = Object.entries(dataQuality?.metrics || {})
  if (!metrics.length) return null

  return (
    <section
      aria-label="Proveniența și calitatea indicatorilor"
      className="rounded-lg border border-slate-700 bg-slate-950/70 p-3"
    >
      <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-sky-300">
        Proveniența și calitatea datelor
      </h4>
      <p className="mb-3 text-[11px] text-slate-400">
        Statutul evaluării: {ASSESSMENT_STATUS_LABELS[dataQuality.assessment_status] || 'necunoscut'}.
        Incertitudinea statistică nu este cuantificată de setul sursă.
      </p>
      <div className="space-y-2">
        {metrics.map(([key, metric]) => (
          <div key={key} className="border-t border-slate-800 pt-2 text-[11px]">
            <div className="flex flex-wrap items-center justify-between gap-1">
              <span className="font-semibold text-slate-200">{metric.label}</span>
              <span className="text-slate-300">
                {VALUE_STATUS_LABELS[metric.value_status] || 'Calitate necunoscută'}
              </span>
            </div>
            <div className="mt-1 text-slate-400">
              Sursă: {metric.source_url ? (
                <a
                  href={metric.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-sky-300 underline"
                >
                  {metric.source_name}
                </a>
              ) : metric.source_name}
              {' · '}Dată de referință: {metric.reference_date || 'necunoscută'}
              {' · '}Ultima actualizare: {metric.last_updated || 'necunoscută'}
            </div>
            <div className="text-slate-400">
              Prospețime: {FRESHNESS_LABELS[metric.freshness] || 'necunoscută'}
              {' · '}Acoperire: {metric.coverage.available_uat_count.toLocaleString('ro-RO')}
              /{metric.coverage.total_uat_count.toLocaleString('ro-RO')} UAT-uri
              {' '}({metric.coverage.percentage.toLocaleString('ro-RO')}%)
            </div>
            <div className="text-slate-500">{metric.uncertainty_note}</div>
          </div>
        ))}
      </div>
    </section>
  )
}

function DossierPanel({ siruta, uatPreview, onClose, onStartSurvey, onPromoteToProject }) {
  const [activeTab, setActiveTab] = useState('overview')

  const [dossier, setDossier] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [assessmentUnavailable, setAssessmentUnavailable] = useState(false)

  // Grant Narrative state
  const [fundingLine, setFundingLine] = useState('PoIDS')
  const [narrative, setNarrative] = useState(null)
  const [narrativeLoading, setNarrativeLoading] = useState(false)
  const [narrativeError, setNarrativeError] = useState(null)

  // BOM Calculator state
  const [bomType, setBomType] = useState('OFFGRID_PV')
  const [bomData, setBomData] = useState(null)
  const [bomLoading, setBomLoading] = useState(false)

  // Permitting Roadmap state
  const [roadmap, setRoadmap] = useState(null)
  const [roadmapLoading, setRoadmapLoading] = useState(false)

  // Idea Generation & Selection Studio state
  const [ideas, setIdeas] = useState([])
  const [ideasLoading, setIdeasLoading] = useState(false)
  const [selectedIdeaId, setSelectedIdeaId] = useState(null)
  const [copiedSection, setCopiedSection] = useState(null)

  // Volunteer Dispatch & CSR Marketplace state
  const [dispatchData, setDispatchData] = useState(null)
  const [csrData, setCsrData] = useState(null)
  const [dispatchLoading, setDispatchLoading] = useState(false)
  const [showAddCsrForm, setShowAddCsrForm] = useState(false)
  const [csrActionLoading, setCsrActionLoading] = useState(false)
  const [newLotForm, setNewLotForm] = useState({
    donor_company: '',
    donor_cui: '',
    material_category: 'SOLAR_PV',
    item_name: 'Panouri Fotovoltaice Monocristaline 450Wp Tier-1',
    quantity_available: 48,
    market_unit_value_eur: 185,
    depot_city: 'Iași',
    freight_rate_eur_per_km: 1.55,
  })

  useEffect(() => {
    setLoading(true)
    setError(null)
    setDossier(null)
    setAssessmentUnavailable(false)
    setNarrative(null)
    setNarrativeError(null)
    setBomData(null)
    setRoadmap(null)
    setDispatchData(null)
    setCsrData(null)
    setShowAddCsrForm(false)
    setIdeas([])
    setSelectedIdeaId(null)

    fetch(`/api/v1/radar/uat/${siruta}/dossier`)
      .then(async (r) => {
        if (r.status === 409) {
          setAssessmentUnavailable(true)
          return null
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        if (data) setDossier(data)
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))

    setIdeasLoading(true)
    fetch(`/api/v1/radar/uat/${siruta}/grant-ideas`)
      .then((r) => (r.ok ? r.json() : []))
      .then((ideaList) => {
        if (Array.isArray(ideaList) && ideaList.length > 0) {
          setIdeas(ideaList)
          setSelectedIdeaId(ideaList[0].idea_id)
          setFundingLine(ideaList[0].primary_programme)
        }
      })
      .catch(() => setIdeas([]))
      .finally(() => setIdeasLoading(false))
  }, [siruta])

  const selectFundingLine = (line) => {
    setFundingLine(line)
    setNarrative(null)
    setNarrativeError(null)
  }

  const copyToClipboard = (text, key) => {
    if (!text) return
    navigator.clipboard.writeText(text)
    setCopiedSection(key)
    setTimeout(() => setCopiedSection(null), 2000)
  }

  const generateNarrative = async (lineOverride, ideaOverride) => {
    const targetLine = (typeof lineOverride === 'string' && lineOverride) ? lineOverride : fundingLine
    const targetIdeaId = (typeof ideaOverride === 'string') ? ideaOverride : selectedIdeaId
    if (typeof lineOverride === 'string' && lineOverride) {
      setFundingLine(lineOverride)
    }
    setNarrative(null)
    setNarrativeLoading(true)
    setNarrativeError(null)
    setActiveTab('overview')
    try {
      const url = `/api/v1/radar/uat/${siruta}/grant-narrative?funding_line=${encodeURIComponent(targetLine)}${targetIdeaId ? `&idea_id=${encodeURIComponent(targetIdeaId)}` : ''}`
      const response = await authRequest(url, { method: 'POST' })
      if (!response.ok) {
        const body = await response.json().catch(() => null)
        throw new Error(body?.detail || `HTTP ${response.status}`)
      }
      setNarrative(await response.json())
    } catch (e) {
      setNarrativeError(e.message || 'Could not generate the grant narrative.')
    } finally {
      setNarrativeLoading(false)
    }
  }

  const downloadMysmisMarkdown = () => {
    if (!narrative?.mysmis_markdown_export) return
    const blob = new Blob([narrative.mysmis_markdown_export], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Cerere_Finantare_MySMIS_${siruta}_${(narrative.funding_line || 'PoIDS').replace(/\s+/g, '_')}.md`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const runBomCalculation = (typeOverride) => {
    const targetType = typeOverride || bomType
    setBomLoading(true)
    authRequest(`/api/v1/radar/uat/${siruta}/calculate-bom`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ intervention_type: targetType }),
    })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then(setBomData)
      .catch((e) => setError(e.message))
      .finally(() => setBomLoading(false))
  }

  const loadPermittingRoadmap = () => {
    setActiveTab('permitting')
    if (roadmap) return
    setRoadmapLoading(true)
    fetch(`/api/v1/radar/uat/${siruta}/permitting-roadmap`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then(setRoadmap)
      .catch((e) => setError(e.message))
      .finally(() => setRoadmapLoading(false))
  }

  const refreshCsrMarketplace = () => {
    return fetch(`/api/v1/radar/uat/${siruta}/csr-marketplace`)
      .then((r) => (r.ok ? r.json() : null))
      .then((csrRes) => {
        if (csrRes) setCsrData(csrRes)
      })
  }

  const triggerVolunteerDispatch = () => {
    setActiveTab('dispatch')
    setDispatchLoading(true)
    Promise.all([
      authRequest(`/api/v1/radar/uat/${siruta}/dispatch-team`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ max_team_size: 4 }),
      }).then((r) => (r.ok ? r.json() : null)),
      fetch(`/api/v1/radar/uat/${siruta}/csr-marketplace`).then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([teamRes, csrRes]) => {
        if (teamRes) setDispatchData(teamRes)
        if (csrRes) setCsrData(csrRes)
      })
      .catch((e) => setError(e.message))
      .finally(() => setDispatchLoading(false))
  }

  const handleCreateCsrLot = (e) => {
    e.preventDefault()
    setCsrActionLoading(true)
    setError(null)
    authRequest('/api/v1/marketplace/lots', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        donor_company: newLotForm.donor_company,
        donor_cui: newLotForm.donor_cui || null,
        material_category: newLotForm.material_category,
        item_name: newLotForm.item_name,
        quantity_available: Number(newLotForm.quantity_available),
        market_unit_value_eur: Number(newLotForm.market_unit_value_eur),
        depot_city: newLotForm.depot_city,
        freight_rate_eur_per_km: Number(newLotForm.freight_rate_eur_per_km),
      }),
    })
      .then(async (r) => {
        if (!r.ok) {
          const errBody = await r.json().catch(() => ({}))
          throw new Error(errBody.detail || `HTTP ${r.status}`)
        }
        return r.json()
      })
      .then(() => {
        setShowAddCsrForm(false)
        setNewLotForm((prev) => ({ ...prev, donor_company: '', donor_cui: '' }))
        return refreshCsrMarketplace()
      })
      .catch((err) => setError(err.message))
      .finally(() => setCsrActionLoading(false))
  }

  const handleAllocateLot = (lotId, usableQty) => {
    setCsrActionLoading(true)
    setError(null)
    authRequest(`/api/v1/radar/uat/${siruta}/csr-allocations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lot_id: lotId, quantity: usableQty }),
    })
      .then(async (r) => {
        if (!r.ok) {
          const errBody = await r.json().catch(() => ({}))
          throw new Error(errBody.detail || `HTTP ${r.status}`)
        }
        return r.json()
      })
      .then(() => refreshCsrMarketplace())
      .catch((err) => setError(err.message))
      .finally(() => setCsrActionLoading(false))
  }

  const handleRevokeAllocation = (allocationId) => {
    setCsrActionLoading(true)
    setError(null)
    authRequest(`/api/v1/radar/uat/${siruta}/csr-allocations/${allocationId}`, {
      method: 'DELETE',
    })
      .then(async (r) => {
        if (!r.ok) {
          const errBody = await r.json().catch(() => ({}))
          throw new Error(errBody.detail || `HTTP ${r.status}`)
        }
        return r.json()
      })
      .then(() => refreshCsrMarketplace())
      .catch((err) => setError(err.message))
      .finally(() => setCsrActionLoading(false))
  }

  const handleDeleteLot = (lotId) => {
    setCsrActionLoading(true)
    setError(null)
    authRequest(`/api/v1/marketplace/lots/${lotId}`, {
      method: 'DELETE',
    })
      .then(async (r) => {
        if (!r.ok) {
          const errBody = await r.json().catch(() => ({}))
          throw new Error(errBody.detail || `HTTP ${r.status}`)
        }
        return r.json()
      })
      .then(() => refreshCsrMarketplace())
      .catch((err) => setError(err.message))
      .finally(() => setCsrActionLoading(false))
  }

  return (
    <div
      role="dialog"
      aria-label="EU Project Dossier"
      className="drawer sidebar absolute right-0 top-0 z-20 flex h-full w-full max-w-lg flex-col overflow-y-auto border-l border-slate-800 bg-slate-900/95 p-5 shadow-2xl backdrop-blur transition-all"
    >
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-bold text-white">EU Project Dossier</h2>
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="close-button rounded p-1 text-slate-400 hover:bg-slate-700 hover:text-white"
        >
          <X size={20} />
        </button>
      </div>

      {loading && (
        <div className="space-y-3 py-4">
          <div className="flex items-center gap-2 text-slate-300">
            <Loader2 className="animate-spin text-orange-500" size={18} /> Loading dossier…
          </div>
          <div className="h-16 animate-pulse rounded-lg bg-slate-800" />
          <div className="h-24 animate-pulse rounded-lg bg-slate-800" />
          <div className="h-32 animate-pulse rounded-lg bg-slate-800" />
        </div>
      )}

      {error && (
        <div className="mb-3 rounded bg-red-900/50 p-3 text-sm text-red-200 border border-red-700">
          Backend error: {error}
        </div>
      )}

      {assessmentUnavailable && (
        <div className="space-y-3 rounded-lg border border-slate-600 bg-slate-800/80 p-4">
          <div>
            <h3 className="text-lg font-bold text-white">
              {uatPreview?.uat_name || `SIRUTA ${siruta}`}
            </h3>
            <p className="text-sm text-slate-400">
              {uatPreview?.county ? `${uatPreview.county} · ` : ''}SIRUTA {siruta}
            </p>
          </div>
          <p className="text-sm leading-relaxed text-slate-200">
            Vulnerability indicators are unavailable for this UAT. No RVI score or
            infrastructure deficit values have been estimated. A representative,
            validated assessment is needed before indicator-driven project tools can be used.
          </p>
          <AssessmentAnalytics siruta={siruta} />
          {onStartSurvey && (
            <button
              type="button"
              onClick={() => onStartSurvey({
                siruta,
                uat_name: uatPreview?.uat_name || '',
                county: uatPreview?.county || '',
              })}
              className="w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-sky-500"
            >
              Start field survey
            </button>
          )}
        </div>
      )}

      {dossier && (
        <div className="space-y-4">
          <AssessmentAnalytics siruta={siruta} />
          {/* Header Profile */}
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-xl font-bold text-white">{dossier.uat_profile.uat_name}</h3>
              <span className={`rounded px-2 py-0.5 text-xs font-bold text-white ${tierStyle(dossier.uat_profile.priority_tier).badge}`}>
                {dossier.uat_profile.priority_tier}
              </span>
            </div>
            <p className="text-sm text-slate-400">
              {dossier.uat_profile.county} · SIRUTA {dossier.uat_profile.siruta} · RVI {dossier.uat_profile.rvi_score.toFixed(1)} · {dossier.uat_profile.population.toLocaleString('ro-RO')} loc.
            </p>
          </div>

          {/* Geothermal Concession Badge/Card */}
          {dossier.uat_profile.has_geothermal && (
            <div className="rounded-lg border border-rose-500/50 bg-rose-950/40 p-3 text-xs text-rose-200">
              <div className="flex items-center gap-1.5 font-bold text-rose-300 mb-1">
                <span>♨️</span>
                <span>Zăcământ Geotermal ANRM Activ ({dossier.uat_profile.geothermal_licenses_count} concesiuni)</span>
              </div>
              <div className="space-y-0.5 text-[11px] text-slate-300">
                {dossier.uat_profile.geothermal_perimeters?.length > 0 && (
                  <div>
                    <span className="text-slate-400 font-medium">Perimetre: </span>
                    <span className="text-rose-200 font-semibold">{dossier.uat_profile.geothermal_perimeters.join(', ')}</span>
                  </div>
                )}
                {dossier.uat_profile.geothermal_operators?.length > 0 && (
                  <div>
                    <span className="text-slate-400 font-medium">Operatori: </span>
                    <span className="text-slate-200">{dossier.uat_profile.geothermal_operators.join(', ')}</span>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Quick Launch into Projects Pipeline */}
          {onPromoteToProject && (
            <button
              type="button"
              onClick={() => onPromoteToProject(dossier.uat_profile.siruta)}
              className="w-full flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 py-2 px-3 font-bold text-white text-xs shadow-lg shadow-blue-900/40 transition-all border border-blue-400/30"
            >
              <FolderGit2 size={15} /> Lansează Proiect în Pipeline EWB-RO
            </button>
          )}

          {/* Core Deficit StatCards (always visible for E2E & quick triage) */}

          <div className="grid grid-cols-1 gap-2">
            <StatCard icon={Droplets} label="Fără canalizare" value={pct(dossier.identified_deficits.sanitation_percent / 100)} tone="bg-blue-600" />
            <StatCard icon={Zap} label="Neelectrificate" value={pct(dossier.identified_deficits.offgrid_percent / 100)} tone="bg-amber-600" />
            <StatCard icon={GraduationCap} label="Risc abandon școlar" value={pct(dossier.identified_deficits.education_risk_percent / 100)} tone="bg-purple-600" />
          </div>
          <DataTrustPanel dataQuality={dossier.data_quality} />

          {/* Primary Action Bar (Export PDF & Grant Narrative always visible) */}
          <div className="flex flex-wrap gap-2">
            <a
              href={`/api/v1/radar/uat/${siruta}/export-pdf`}
              className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-orange-600 px-3 py-2 text-sm font-semibold text-white hover:bg-orange-500 transition"
            >
              <FileDown size={16} /> Export PDF
            </a>
            <button
              type="button"
              onClick={() => generateNarrative()}
              disabled={narrativeLoading}
              aria-busy={narrativeLoading}
              className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50 transition"
            >
              {narrativeLoading ? <Loader2 className="animate-spin" size={16} /> : <Sparkles size={16} />}
              {narrativeLoading
                ? 'Generating draft…'
                : narrative
                  ? 'Regenerate Grant Narrative'
                  : 'Generate Grant Narrative'}
            </button>
          </div>

          {/* Module Navigation Tabs */}
          <div className="grid grid-cols-4 gap-1 rounded-lg bg-slate-800/90 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setActiveTab('overview')}
              className={`rounded-md py-1.5 px-2 transition ${activeTab === 'overview' ? 'bg-slate-700 text-white shadow' : 'text-slate-400 hover:text-white'}`}
            >
              Dosar UE
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveTab('bom')
                if (!bomData) runBomCalculation('OFFGRID_PV')
              }}
              className={`flex items-center justify-center gap-1 rounded-md py-1.5 px-2 transition ${activeTab === 'bom' ? 'bg-orange-600 text-white shadow' : 'text-slate-400 hover:text-white'}`}
            >
              <Calculator size={12} /> BOM
            </button>
            <button
              type="button"
              onClick={loadPermittingRoadmap}
              className={`flex items-center justify-center gap-1 rounded-md py-1.5 px-2 transition ${activeTab === 'permitting' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-white'}`}
            >
              <Scale size={12} /> Avize
            </button>
            <button
              type="button"
              onClick={triggerVolunteerDispatch}
              className={`flex items-center justify-center gap-1 rounded-md py-1.5 px-2 transition ${activeTab === 'dispatch' ? 'bg-indigo-600 text-white shadow' : 'text-slate-400 hover:text-white'}`}
            >
              <Users size={12} /> Echipă
            </button>
          </div>

          {/* TAB 1: OVERVIEW, EU FUNDING MATRIX & MYSMIS 2021+ FINANCIAL ENGINE */}
          {activeTab === 'overview' && (
            <div className="space-y-4">
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Justificare inginerească și încadrare strategică
                </h4>
                <p className="rounded-lg bg-slate-800/80 p-3 text-xs leading-relaxed text-slate-200 border border-slate-700/60">
                  {dossier.engineering_justification.text}
                </p>
              </div>

              {dossier.recommended_interventions.length > 0 && (
                <div>
                  <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Intervenții tehnice dimensionate
                  </h4>
                  <ul className="list-inside list-disc space-y-1 rounded-lg bg-slate-800/80 p-3 text-xs text-slate-200 border border-slate-700/60">
                    {dossier.recommended_interventions.map((iv, i) => (
                      <li key={i}>{iv.description}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* DYNAMIC IDEA GENERATION & SELECTION STUDIO */}
              {ideas.length > 0 && (
                <div className="space-y-2.5 rounded-xl border border-sky-500/40 bg-gradient-to-br from-slate-900 via-slate-900/95 to-sky-950/40 p-3.5 shadow-lg">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
                        <Sparkles size={14} />
                      </span>
                      <h4 className="text-xs font-bold uppercase tracking-wider text-white">
                        Studio Concepte &amp; Idei de Proiect
                      </h4>
                    </div>
                    <span className="rounded bg-sky-950 border border-sky-600/50 px-2 py-0.5 text-[10px] font-bold text-sky-300">
                      {ideas.length} Concepte Recomandate
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-300 leading-relaxed">
                    Selectează o idee optimizată pentru vulnerabilitățile locale pentru a genera automat cererea MySMIS 2021+:
                  </p>

                  <div className="space-y-2 pt-1">
                    {ideas.map((idea) => {
                      const isSelected = selectedIdeaId === idea.idea_id
                      return (
                        <div
                          key={idea.idea_id}
                          onClick={() => {
                            setSelectedIdeaId(idea.idea_id)
                            setFundingLine(idea.primary_programme)
                            setNarrative(null)
                          }}
                          className={`cursor-pointer rounded-lg p-3 transition border ${
                            isSelected
                              ? 'border-sky-400 bg-sky-950/70 shadow-md ring-1 ring-sky-400/50'
                              : 'border-slate-700/80 bg-slate-800/70 hover:border-slate-500 hover:bg-slate-800'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2 mb-1">
                            <div className="flex items-center gap-2">
                              <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
                                idea.idea_id === 'idea-geothermal' ? 'bg-rose-500/20 text-rose-400' :
                                idea.idea_id === 'idea-offgrid-pv' ? 'bg-amber-500/20 text-amber-400' :
                                idea.idea_id === 'idea-wetlands' ? 'bg-cyan-500/20 text-cyan-400' :
                                idea.idea_id === 'idea-edupod' ? 'bg-purple-500/20 text-purple-400' :
                                'bg-indigo-500/20 text-indigo-400'
                              }`}>
                                {idea.idea_id === 'idea-geothermal' ? <Flame size={16} /> :
                                 idea.idea_id === 'idea-offgrid-pv' ? <Zap size={16} /> :
                                 idea.idea_id === 'idea-wetlands' ? <Droplets size={16} /> :
                                 idea.idea_id === 'idea-edupod' ? <GraduationCap size={16} /> :
                                 <Layers size={16} />}
                              </span>
                              <div>
                                <span className="font-bold text-white text-xs leading-tight block">
                                  {idea.title}
                                </span>
                                <span className={`inline-block mt-0.5 rounded px-1.5 py-0.2 text-[9px] font-bold ${
                                  idea.idea_id === 'idea-geothermal' ? 'bg-rose-950 border border-rose-600/50 text-rose-300' :
                                  idea.idea_id === 'idea-offgrid-pv' ? 'bg-amber-950 border border-amber-600/50 text-amber-300' :
                                  idea.idea_id === 'idea-wetlands' ? 'bg-cyan-950 border border-cyan-600/50 text-cyan-300' :
                                  idea.idea_id === 'idea-edupod' ? 'bg-purple-950 border border-purple-600/50 text-purple-300' :
                                  'bg-indigo-950 border border-indigo-600/50 text-indigo-300'
                                }`}>
                                  {idea.badge}
                                </span>
                              </div>
                            </div>
                            <div className="text-right shrink-0">
                              <span className="rounded bg-emerald-950/90 border border-emerald-600/60 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-300">
                                {idea.relevance_score.toFixed(0)}% Relevanță
                              </span>
                            </div>
                          </div>

                          <p className="text-[11px] text-slate-300 leading-relaxed mt-1 mb-2">
                            {idea.rationale_ro}
                          </p>

                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-700/60 pt-2 text-[10px]">
                            <div className="space-x-2 text-slate-300">
                              <span>Grant est.: <strong className="text-emerald-400 font-mono">{eur(idea.estimated_grant_eur)}</strong></span>
                              <span className="text-slate-500">·</span>
                              <span>Grup: <strong className="text-slate-200">{idea.direct_beneficiaries_label}</strong></span>
                            </div>
                            <span className={`font-semibold ${isSelected ? 'text-sky-300 font-bold' : 'text-slate-400'}`}>
                              {isSelected ? '✓ Concept Selectat' : 'Click pentru selecție'}
                            </span>
                          </div>
                        </div>
                      )
                    })}
                  </div>

                  <button
                    type="button"
                    disabled={narrativeLoading}
                    onClick={() => generateNarrative()}
                    className="w-full flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-sky-600 to-blue-600 hover:from-sky-500 hover:to-blue-500 py-2.5 px-3 font-bold text-white text-xs shadow-md shadow-sky-900/40 transition-all border border-sky-400/40 disabled:opacity-50 mt-1"
                  >
                    {narrativeLoading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                    {narrativeLoading ? 'Se redactează cererea MySMIS...' : 'Generează Cerere MySMIS 2021+ pentru Ideea Selectată'}
                  </button>
                </div>
              )}

              {/* Interactive Multi-Programme EU Funding Eligibility Matrix */}
              {dossier.eligible_eu_funding_lines.length > 0 && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Apeluri de Finanțare UE &amp; Naționale Eligibile ({dossier.eligible_eu_funding_lines.length})
                    </h4>
                    <span className="text-[10px] text-sky-400">Click pe un apel pentru a-l selecta și genera draftul</span>
                  </div>
                  <div className="space-y-2">
                    {dossier.eligible_eu_funding_lines.map((f, i) => {
                      const progKey = f.programme_key || 'PoIDS'
                      const isSelected = fundingLine === progKey
                      return (
                        <button
                          type="button"
                          key={i}
                          aria-pressed={isSelected}
                          disabled={narrativeLoading}
                          onClick={() => generateNarrative(progKey)}
                          className={`w-full text-left rounded-lg p-2.5 border transition text-xs space-y-1.5 disabled:cursor-not-allowed disabled:opacity-60 ${
                            isSelected
                              ? 'bg-blue-950/70 border-blue-500 shadow-md shadow-blue-950/50'
                              : 'bg-slate-800/80 border-slate-700/70 hover:border-slate-500'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-bold text-white leading-snug">{f.name}</span>
                            <span className="shrink-0 rounded bg-emerald-600/90 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                              ETF {Number(f.estimated_etf_score ?? 85).toFixed(1)}/100
                            </span>
                          </div>
                          {f.description && (
                            <p className="text-[11px] text-slate-300 leading-relaxed">{f.description}</p>
                          )}
                          <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px]">
                            <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-sky-300 border border-slate-700">
                              {f.call_code || 'MYSMIS-2025'}
                            </span>
                            <span className="rounded bg-emerald-950/80 px-1.5 py-0.5 font-semibold text-emerald-300 border border-emerald-700/50">
                              Grant: {Number(f.grant_intensity_pct ?? 98).toFixed(0)}% (Cofin. UAT: {Number(f.uat_cofinancing_pct ?? 2).toFixed(0)}%)
                            </span>
                            <span className="rounded bg-amber-950/80 px-1.5 py-0.5 font-mono text-amber-300 border border-amber-700/50">
                              Plafon: {Number(f.max_grant_eur ?? 2000000).toLocaleString('ro-RO')} EUR
                            </span>
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}

              <div className="space-y-3 rounded-lg border border-blue-500/30 bg-blue-950/30 p-3">
                <div>
                  <label htmlFor="grant-funding-line" className="mb-1 block text-xs font-semibold text-slate-200">
                    Alege Programul / Apelul de Finanțare
                  </label>
                  <select
                    id="grant-funding-line"
                    value={fundingLine}
                    disabled={narrativeLoading}
                    onChange={(e) => selectFundingLine(e.target.value)}
                    className="w-full rounded bg-slate-900 px-2.5 py-2 text-xs font-semibold text-white border border-slate-700 disabled:opacity-60"
                  >
                    <option value="Fondul pentru Modernizare - Geotermie">Fondul pentru Modernizare — Geotermie (100% Grant · Schimbătoare Titan)</option>
                    <option value="Programul Regional - Geotermie">Programul Regional — Geotermie (98% Grant FEDR · Termoficare)</option>
                    <option value="PoIDS">PoIDS 2021–2027 (98% Grant FSE+/FEDR · Max 2M EUR)</option>
                    <option value="Fondul pentru Modernizare">Fondul pentru Modernizare / AFM (100% Grant PV Off-Grid)</option>
                    <option value="AFIR Fitodepurare">PNRR C1 / AFIR DR-27 (95% Grant Fitodepurare NTPA-001)</option>
                    <option value="PNRAS">PNRAS / PNRR C15 (100% Grant EduPod Digital · Max 300k EUR)</option>
                    <option value="Programul Regional">Programul Regional 2021–2027 (98% Grant FEDR Micro-Rețele)</option>
                  </select>
                </div>
                <p className="text-[11px] leading-relaxed text-slate-300">
                  Selected programme: <span className="font-semibold text-white">{fundingLine}</span>.
                  Use “Grant Narrative” above to generate a structured draft for {dossier.uat_profile.uat_name}.
                  Review programme rules, eligibility, and all figures before using it in an application.
                </p>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-700 bg-slate-900/80 px-3 py-2">
                  <span className="text-[11px] text-slate-300">Programme details:</span>
                  <a
                    href={(FUNDING_PROGRAMME_LINKS[fundingLine] || FUNDING_PROGRAMME_LINKS.PoIDS).href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs font-semibold text-sky-300 underline decoration-sky-500/50 underline-offset-2 hover:text-sky-200"
                  >
                    {(FUNDING_PROGRAMME_LINKS[fundingLine] || FUNDING_PROGRAMME_LINKS.PoIDS).label} ↗
                  </a>
                </div>
                {narrativeLoading && (
                  <p role="status" aria-live="polite" className="text-center text-[11px] text-blue-200">
                    Preparing the funding plan, evaluation scorecard, and narrative sections…
                  </p>
                )}
                {narrativeError && (
                  <div role="alert" className="rounded-md border border-red-700 bg-red-950/60 p-2.5 text-xs text-red-200">
                    <p className="font-semibold">The grant draft could not be generated.</p>
                    <p className="mt-1">{narrativeError}</p>
                    <button
                      type="button"
                      onClick={() => generateNarrative()}
                      className="mt-2 font-semibold text-white underline underline-offset-2"
                    >
                      Try again
                    </button>
                  </div>
                )}
              </div>

              {narrative && (
                <div className="space-y-3 rounded-lg bg-slate-900/95 p-3.5 border border-blue-600/60 shadow-xl">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                    <div>
                      <span className="text-[11px] font-bold uppercase tracking-wider text-blue-400 block">
                        Grant application draft · {narrative.generated_by}
                      </span>
                      <span className="text-xs font-semibold text-white">
                        {narrative.financial_plan?.call_code || narrative.funding_line} · {narrative.financial_plan?.managing_authority}
                      </span>
                    </div>
                    {narrative.mysmis_markdown_export && (
                      <button
                        type="button"
                        onClick={downloadMysmisMarkdown}
                        className="flex items-center gap-1 rounded-md bg-emerald-600 hover:bg-emerald-500 px-2.5 py-1 text-[11px] font-bold text-white transition shadow"
                      >
                        <FileDown size={13} /> Export MySMIS (.md)
                      </button>
                    )}
                  </div>
                  <p className="rounded border border-amber-700/50 bg-amber-950/40 p-2 text-[11px] leading-relaxed text-amber-100">
                    Working draft only. Confirm current call conditions, eligibility, cost assumptions, and legal
                    requirements with the managing authority before submission.
                  </p>

                  {/* 1. MySMIS Co-Financing & HG 907/2016 Financial Plan */}
                  {narrative.financial_plan && (
                    <div className="space-y-2 rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs">
                      <div className="flex items-center justify-between font-bold text-amber-300">
                        <span>1. Structura de Finanțare &amp; Co-Finanțare UAT</span>
                        <span className="rounded bg-emerald-900/80 px-2 py-0.5 text-[10px] text-emerald-200 border border-emerald-600/50">
                          Grant {narrative.financial_plan.grant_intensity_pct}%
                        </span>
                      </div>

                      <div className="space-y-1 text-[11px]">
                        <div className="flex justify-between text-slate-300">
                          <span>Valoare Brută Deviz Tehnic (BOM):</span>
                          <span className="font-mono text-white">{eur(narrative.financial_plan.gross_bom_capex_eur)}</span>
                        </div>
                        <div className="flex justify-between text-emerald-400">
                          <span>Deducere Stocuri CSR Alocate (Aport în Natură):</span>
                          <span className="font-mono font-semibold">-{eur(narrative.financial_plan.csr_in_kind_deduction_eur)}</span>
                        </div>
                        <div className="flex justify-between text-slate-200">
                          <span>Valoare Eligibilă Nerambursabilă (HG 907/2016):</span>
                          <span className="font-mono font-semibold">{eur(narrative.financial_plan.eligible_expenditure_eur)}</span>
                        </div>
                        <div className="flex justify-between border-t border-slate-700 pt-1 text-emerald-300 font-bold text-xs">
                          <span>GRANT NERAMBURSABIL UE / NAȚIONAL ({narrative.financial_plan.grant_intensity_pct}%):</span>
                          <span className="font-mono">{eur(narrative.financial_plan.eu_grant_amount_eur)}</span>
                        </div>
                        <div className="flex justify-between text-amber-300 font-semibold">
                          <span>Cofinanțare Locală UAT ({narrative.financial_plan.uat_cofinancing_pct}% + neeligibil):</span>
                          <span className="font-mono">{eur(narrative.financial_plan.uat_cofinancing_eur)}</span>
                        </div>
                      </div>

                      {/* HG 907/2016 Deviz General Chapters Table */}
                      {narrative.financial_plan.hg907_chapters && (
                        <div className="mt-2 overflow-x-auto rounded border border-slate-700 bg-slate-950/80">
                          <table className="w-full text-left text-[10px] text-slate-300">
                            <thead className="bg-slate-800 text-slate-400 uppercase">
                              <tr>
                                <th className="p-1.5">Cap. HG 907</th>
                                <th className="p-1.5">Denumire Capitol</th>
                                <th className="p-1.5 text-right">Eligibil</th>
                                <th className="p-1.5 text-right">Total EUR</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800">
                              {narrative.financial_plan.hg907_chapters.map((ch) => (
                                <tr key={ch.chapter_code}>
                                  <td className="p-1.5 font-mono font-bold text-sky-300 whitespace-nowrap">{ch.chapter_code}</td>
                                  <td className="p-1.5">{ch.chapter_name}</td>
                                  <td className="p-1.5 text-right font-mono text-emerald-300">{ch.eligible_eur.toLocaleString('ro-RO')}</td>
                                  <td className="p-1.5 text-right font-mono font-semibold text-white">{ch.total_eur.toLocaleString('ro-RO')}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}

                  {/* 2. ETF Evaluation Grid Scorecard (0-100 points) */}
                  {narrative.etf_scorecard && (
                    <div className="space-y-2 rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-sky-300">2. Grila de Evaluare ETF (MySMIS 2021+)</span>
                        <span className="rounded bg-emerald-600 px-2 py-0.5 font-mono text-xs font-bold text-white">
                          {narrative.etf_scorecard.total_score} / 100 pct
                        </span>
                      </div>
                      <div className="text-[10px] text-emerald-300 font-semibold">
                        Statut: {narrative.etf_scorecard.status_label} (Prag minim: {narrative.etf_scorecard.quality_threshold} pct)
                      </div>
                      <div className="space-y-1.5 pt-1">
                        {narrative.etf_scorecard.criteria.map((c) => (
                          <div key={c.code} className="rounded bg-slate-900/90 p-2 border border-slate-800 text-[10px]">
                            <div className="flex justify-between font-semibold text-white">
                              <span>{c.code}. {c.title}</span>
                              <span className="font-mono text-emerald-400 shrink-0 ml-2">{c.score} / {c.max_score}p</span>
                            </div>
                            <p className="text-slate-400 mt-0.5">{c.justification}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 3. DNSH Compliance Matrix (Reg. EU 2020/852 Art. 17) */}
                  {narrative.dnsh_matrix && (
                    <div className="space-y-1.5 rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs">
                      <div className="flex items-center justify-between font-bold text-emerald-300">
                        <span>3. Matricea DNSH (Reg. UE 2020/852 Art. 17)</span>
                        <span className="text-[10px] bg-emerald-950 border border-emerald-700 px-1.5 py-0.5 rounded text-emerald-300">
                          6/6 Obiective Conforme
                        </span>
                      </div>
                      <div className="grid grid-cols-1 gap-1.5 text-[10px]">
                        {narrative.dnsh_matrix.map((d) => (
                          <div key={d.objective_code} className="rounded bg-slate-900/80 p-2 border border-slate-800">
                            <div className="flex justify-between font-semibold text-white">
                              <span>{d.objective_name}</span>
                              <span className="text-emerald-400 font-bold">CONFORM</span>
                            </div>
                            <p className="text-slate-400 mt-0.5">{d.technical_compliance_justification}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Project Title Banner */}
                  {narrative.project_title && (
                    <div className="rounded-lg bg-blue-950/70 p-3 border border-blue-500/60 shadow">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-blue-300">Titlu Proiect (MySMIS 2021+)</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(narrative.project_title, 'title')}
                          className="flex items-center gap-1 rounded bg-slate-800 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'title' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'title' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      <p className="mt-1 font-bold text-white text-xs leading-snug">{narrative.project_title}</p>
                    </div>
                  )}

                  {/* SMART Objectives */}
                  {(narrative.obiectiv_general || narrative.obiective_specifice?.length > 0) && (
                    <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-sky-300">Obiective SMART</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(`${narrative.obiectiv_general}\n\n${(narrative.obiective_specifice || []).join('\n')}`, 'objectives')}
                          className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'objectives' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'objectives' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      {narrative.obiectiv_general && (
                        <div className="rounded bg-slate-900/80 p-2 border border-slate-800 text-[11px]">
                          <span className="text-[10px] font-bold uppercase text-slate-400 block mb-0.5">Obiectiv General:</span>
                          <p className="text-slate-200 leading-relaxed">{narrative.obiectiv_general}</p>
                        </div>
                      )}
                      {narrative.obiective_specifice?.length > 0 && (
                        <div className="space-y-1">
                          <span className="text-[10px] font-bold uppercase text-slate-400 block">Obiective Specifice:</span>
                          {narrative.obiective_specifice.map((os, idx) => (
                            <div key={idx} className="rounded bg-slate-900/60 p-1.5 text-[10px] text-slate-300 border border-slate-800/80">
                              {os}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Quantified Target Group */}
                  {narrative.grup_tinta_cuantificat && (
                    <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-amber-300">Grup Țintă Cuantificat</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(narrative.grup_tinta_cuantificat, 'targetGroup')}
                          className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'targetGroup' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'targetGroup' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      <p className="text-[11px] leading-relaxed text-slate-200">{narrative.grup_tinta_cuantificat}</p>
                    </div>
                  )}

                  {/* Work Packages (WP1-WP4) */}
                  {narrative.pachete_de_lucru?.length > 0 && (
                    <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-indigo-300">Plan de Implementare — Pachete de Lucru (WP1–WP4)</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(narrative.pachete_de_lucru.map(w => `${w.code}: ${w.title} (${w.duration})\nLivrabile: ${w.deliverables}\nResponsabil: ${w.responsible}`).join('\n\n'), 'wp')}
                          className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'wp' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'wp' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      <div className="space-y-1.5">
                        {narrative.pachete_de_lucru.map((wp) => (
                          <div key={wp.code} className="rounded bg-slate-900/80 p-2 border border-slate-800 text-[10px]">
                            <div className="flex justify-between font-bold text-white mb-0.5">
                              <span className="text-sky-300">{wp.code}: {wp.title}</span>
                              <span className="font-mono text-amber-300 shrink-0 ml-2">{wp.duration}</span>
                            </div>
                            <p className="text-slate-300"><strong className="text-slate-400">Livrabile:</strong> {wp.deliverables}</p>
                            <p className="text-slate-400 mt-0.5"><strong className="text-slate-500">Responsabil:</strong> {wp.responsible}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* MySMIS Monitoring KPIs (RCO/RCR) */}
                  {narrative.indicatori_monitorizare?.length > 0 && (
                    <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-emerald-300">Indicatori Oficiali de Monitorizare (MySMIS)</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(narrative.indicatori_monitorizare.map(k => `${k.code} ${k.name} | Tinta: ${k.target} | Sursa: ${k.source}`).join('\n'), 'kpis')}
                          className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'kpis' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'kpis' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      <div className="overflow-x-auto rounded border border-slate-700 bg-slate-950/80">
                        <table className="w-full text-left text-[10px] text-slate-300">
                          <thead className="bg-slate-800 text-slate-400 uppercase">
                            <tr>
                              <th className="p-1.5">Cod</th>
                              <th className="p-1.5">Denumire Indicator</th>
                              <th className="p-1.5 text-center">Țintă</th>
                              <th className="p-1.5">Sursă</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800">
                            {narrative.indicatori_monitorizare.map((kpi, idx) => (
                              <tr key={idx}>
                                <td className="p-1.5 font-mono font-bold text-emerald-300 whitespace-nowrap">{kpi.code}</td>
                                <td className="p-1.5">{kpi.name}</td>
                                <td className="p-1.5 text-center font-mono font-semibold text-white whitespace-nowrap">{kpi.target}</td>
                                <td className="p-1.5 text-slate-400">{kpi.source}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {/* Risk Matrix & Mitigation */}
                  {narrative.matrice_riscuri?.length > 0 && (
                    <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-rose-300">Matricea Riscurilor &amp; Măsuri de Mitigare</span>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(narrative.matrice_riscuri.map(r => `Risc: ${r.risk} (Prob: ${r.prob}, Impact: ${r.impact})\nMitigare: ${r.mitigation}`).join('\n\n'), 'risks')}
                          className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                        >
                          {copiedSection === 'risks' ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                          {copiedSection === 'risks' ? 'Copiat!' : 'Copiază'}
                        </button>
                      </div>
                      <div className="space-y-1.5">
                        {narrative.matrice_riscuri.map((r, idx) => (
                          <div key={idx} className="rounded bg-slate-900/80 p-2 border border-slate-800 text-[10px]">
                            <div className="flex justify-between font-semibold text-white">
                              <span>{r.risk}</span>
                              <span className="text-amber-300 shrink-0 ml-2 font-mono">P: {r.prob} / I: {r.impact}</span>
                            </div>
                            <p className="text-slate-300 mt-1"><strong className="text-emerald-400">Măsură mitigare:</strong> {r.mitigation}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 4. Formal MySMIS 2021+ Narrative Sections */}
                  <div className="space-y-2.5 pt-1">
                    <div className="text-xs font-bold text-blue-300">
                      Secțiuni Narative Redactate (Ghidul Solicitantului MySMIS 2021+)
                    </div>
                    {[
                      ['Justificarea Nevoii', narrative.justificarea_nevoii, 'justificare'],
                      ['Descrierea Activităților', narrative.descrierea_activitatilor, 'activitati'],
                      ['Rezultate și Indicatori', narrative.rezultate_si_indicatori, 'rezultate'],
                      ['Sustenabilitate', narrative.sustenabilitate, 'sustenabilitate'],
                      ['Buget Sumar', narrative.buget_sumar, 'buget'],
                    ].map(([title, body, key]) => (
                      <div key={key} className="rounded bg-slate-800/80 p-2.5 border border-slate-700/70">
                        <div className="flex items-center justify-between mb-1">
                          <h5 className="text-xs font-bold uppercase text-white">{title}</h5>
                          <button
                            type="button"
                            onClick={() => copyToClipboard(body, key)}
                            className="flex items-center gap-1 rounded bg-slate-900 hover:bg-slate-700 px-2 py-0.5 text-[10px] text-slate-300 transition"
                          >
                            {copiedSection === key ? <Check size={11} className="text-emerald-400" /> : <Copy size={11} />}
                            {copiedSection === key ? 'Copiat!' : 'Copiază'}
                          </button>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-slate-300">{body}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {onStartSurvey && (
                <button
                  type="button"
                  onClick={() => onStartSurvey(dossier.uat_profile)}
                  className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                >
                  <ClipboardCheck size={15} /> Deschide Fișa de Audit Teren (PWA) pentru {dossier.uat_profile.uat_name}
                </button>
              )}
            </div>
          )}

          {/* TAB 2: DETERMINISTIC ENGINEERING SIZING & BOM */}
          {activeTab === 'bom' && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <select
                  value={bomType}
                  onChange={(e) => {
                    setBomType(e.target.value)
                    runBomCalculation(e.target.value)
                  }}
                  className="flex-1 rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white border border-slate-700"
                >
                  <option value="OFFGRID_PV">Solar PV + Stocare LiFePO4 (SR EN 62124)</option>
                  <option value="SANITATION">Fitodepurare HSSF CW + Imhoff (NTPA-001)</option>
                  <option value="EDUCATION">Centru Digital EduPod Containerizat</option>
                  <option value="INTEGRATED">Intervenție Integrată Completă (UAT)</option>
                </select>
              </div>

              {bomLoading && (
                <div className="flex items-center gap-2 text-xs text-slate-300 py-4">
                  <Loader2 size={16} className="animate-spin text-orange-400" /> Se dimensionează devizul tehnic...
                </div>
              )}

              {bomData && (
                <div className="space-y-3">
                  <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700">
                    <div className="text-xs font-bold uppercase text-orange-400 mb-2">
                      Parametri Tehnici Dimensionați
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      {bomData.engineering_parameters.pv_kwp && (
                        <div className="bg-slate-900/70 p-2 rounded">
                          <span className="text-slate-400 block">Putere PV Instalată</span>
                          <span className="font-bold text-white">{bomData.engineering_parameters.pv_kwp} kWp (PSH iarnă: {bomData.engineering_parameters.winter_psh}h)</span>
                        </div>
                      )}
                      {bomData.engineering_parameters.battery_kwh && (
                        <div className="bg-slate-900/70 p-2 rounded">
                          <span className="text-slate-400 block">Baterie LiFePO4 (DoD 80%)</span>
                          <span className="font-bold text-white">{bomData.engineering_parameters.battery_kwh} kWh</span>
                        </div>
                      )}
                      {bomData.engineering_parameters.inverter_kva && (
                        <div className="bg-slate-900/70 p-2 rounded">
                          <span className="text-slate-400 block">Invertor Hibrid (Surge 2.5x)</span>
                          <span className="font-bold text-white">{bomData.engineering_parameters.inverter_kva} kVA (vârf {bomData.engineering_parameters.inverter_surge_kva} kVA)</span>
                        </div>
                      )}
                      {bomData.engineering_parameters.wetland_area_m2 && (
                        <div className="bg-slate-900/70 p-2 rounded">
                          <span className="text-slate-400 block">Bazin Fitodepurare (NTPA-001)</span>
                          <span className="font-bold text-white">{bomData.engineering_parameters.wetland_area_m2} m² ({bomData.engineering_parameters.connected_pe} l.e.)</span>
                        </div>
                      )}
                      {bomData.engineering_parameters.student_stations && (
                        <div className="bg-slate-900/70 p-2 rounded">
                          <span className="text-slate-400 block">Stații Studiu EduPod</span>
                          <span className="font-bold text-white">{bomData.engineering_parameters.student_stations} posturi ({bomData.engineering_parameters.container_size_ft}ft HC)</span>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 space-y-1.5 text-xs">
                    <div className="flex justify-between text-slate-300">
                      <span>Echipamente &amp; Materiale:</span>
                      <span className="font-mono">{eur(bomData.subtotal_equipment_eur)}</span>
                    </div>
                    <div className="flex justify-between text-slate-300">
                      <span>Manoperă, Proiectare &amp; Avize:</span>
                      <span className="font-mono">{eur(bomData.subtotal_works_labor_eur)}</span>
                    </div>
                    <div className="flex justify-between text-slate-300">
                      <span>Rezervă Neprevăzute (10%):</span>
                      <span className="font-mono">{eur(bomData.contingency_reserve_eur)}</span>
                    </div>
                    <div className="flex justify-between border-t border-slate-700 pt-1.5 text-sm font-bold text-orange-400">
                      <span>TOTAL CAPEX INVESTIȚIE:</span>
                      <span className="font-mono">{eur(bomData.total_project_capex_eur)}</span>
                    </div>
                  </div>

                  <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-700 bg-slate-900/80">
                    <table className="w-full text-left text-[11px] text-slate-300">
                      <thead className="bg-slate-800 text-slate-400 uppercase">
                        <tr>
                          <th className="p-2">Articol Deviz</th>
                          <th className="p-2 text-right">Cant.</th>
                          <th className="p-2 text-right">Total EUR</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800">
                        {bomData.itemized_bom.map((item, idx) => (
                          <tr key={idx}>
                            <td className="p-2">{item.description}</td>
                            <td className="p-2 text-right font-mono">{item.qty} {item.unit}</td>
                            <td className="p-2 text-right font-mono text-white">{item.total_eur.toLocaleString('ro-RO')}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: PERMITTING ROADMAP (Compliance Navigator) */}
          {activeTab === 'permitting' && (
            <div className="space-y-3">
              {roadmapLoading && (
                <div className="flex items-center gap-2 text-xs text-slate-300 py-4">
                  <Loader2 size={16} className="animate-spin text-emerald-400" /> Se generează foaia de parcurs legislativă...
                </div>
              )}
              {roadmap && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between rounded-lg bg-emerald-950/60 border border-emerald-700/60 p-2.5 text-xs">
                    <span className="flex items-center gap-1.5 text-emerald-300 font-semibold">
                      <ShieldCheck size={16} /> Drum Critic Avizare: ~{roadmap.total_estimated_critical_path_days} zile
                    </span>
                    {roadmap.fast_track_solar_exemption && (
                      <span className="rounded bg-emerald-700/80 px-2 py-0.5 text-[10px] font-bold text-white">
                        Exceptare AC Legea 50/1991 Art. 11(m)
                      </span>
                    )}
                  </div>

                  <div className="space-y-2">
                    {roadmap.steps.map((s) => (
                      <div key={s.step_number} className="rounded-lg bg-slate-800/90 p-3 border border-slate-700 text-xs space-y-1">
                        <div className="flex items-center justify-between font-bold text-white">
                          <span>{s.step_number}. {s.document_name}</span>
                          <span className="text-[11px] text-orange-400">{s.estimated_days} zile</span>
                        </div>
                        <div className="text-slate-400">
                          <strong>Autoritate:</strong> {s.issuing_authority}
                        </div>
                        <div className="text-slate-400">
                          <strong>Temei Legal:</strong> {s.legal_basis}
                        </div>
                        <div className="text-emerald-300">
                          <strong>Asumare / Semnătură:</strong> {s.mandatory_signoff}
                        </div>
                      </div>
                    ))}
                  </div>

                  <div>
                    <h5 className="mb-1 text-xs font-bold uppercase text-slate-400">
                      Dosar Administrativ Pre-Completat (Markdown)
                    </h5>
                    <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-950 p-3 text-[11px] text-slate-300 border border-slate-800 font-mono">
                      {roadmap.administrative_dossier_markdown}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 4: PRO BONO VOLUNTEER DISPATCH & CSR MARKETPLACE */}
          {activeTab === 'dispatch' && (
            <div className="space-y-3">
              {dispatchLoading && (
                <div className="flex items-center gap-2 text-xs text-slate-300 py-4">
                  <Loader2 size={16} className="animate-spin text-indigo-400" /> Se calculează distanțele Haversine și stocurile CSR...
                </div>
              )}

              {dispatchData && (
                <div className="space-y-2.5">
                  <div className="rounded-lg bg-indigo-950/60 border border-indigo-700/60 p-2.5 text-xs">
                    <div className="flex items-center justify-between font-bold text-indigo-200">
                      <span>Echipă Pro Bono Mobilizată ({dispatchData.dispatched_team.length} ingineri)</span>
                      <span className="rounded bg-indigo-600 px-2 py-0.5 text-white">
                        Readiness: {dispatchData.readiness_score_pct}%
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-indigo-300">{dispatchData.mobilization_order_summary}</p>
                  </div>

                  {dispatchData.dispatched_team.map((m) => (
                    <div key={m.volunteer.id} className="rounded-lg bg-slate-800/90 p-2.5 border border-slate-700 text-xs flex items-center justify-between">
                      <div>
                        <div className="font-bold text-white">{m.volunteer.name}</div>
                        <div className="text-slate-400 text-[11px]">
                          {m.volunteer.county} · {m.matched_roles.join(', ')}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-mono font-bold text-emerald-400 flex items-center gap-1 justify-end">
                          <MapPin size={12} /> {m.distance_km} km
                        </div>
                        <div className="text-[10px] text-slate-400">~{m.estimated_travel_hours}h deplasare</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {csrData && (
                <div className="space-y-3 pt-3 border-t border-slate-800">
                  {/* Header + Add Lot Toggle */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-xs font-bold text-amber-300">
                      <PackageCheck size={15} /> Stocuri CSR &amp; Alocare Deviz (BOM)
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowAddCsrForm((v) => !v)}
                      className="flex items-center gap-1 rounded-md bg-amber-600/90 hover:bg-amber-500 px-2.5 py-1 text-[11px] font-bold text-slate-950 transition shadow"
                    >
                      <Plus size={12} /> {showAddCsrForm ? 'Închide Formular' : 'Adaugă Lot CSR'}
                    </button>
                  </div>

                  {/* Financial Impact Balance Card */}
                  <div className="rounded-lg bg-slate-800/90 p-2.5 border border-slate-700 text-[11px] space-y-1">
                    <div className="flex justify-between text-slate-300">
                      <span>CAPEX Deviz Tehnic Inițial (BOM):</span>
                      <span className="font-mono font-semibold text-white">{eur(csrData.original_bom_capex_eur)}</span>
                    </div>
                    <div className="flex justify-between text-emerald-400">
                      <span>Economie Netă CSR Alocată ({csrData.allocations?.length || 0} loturi):</span>
                      <span className="font-mono font-bold">-{eur(csrData.allocated_net_capex_savings_eur)}</span>
                    </div>
                    <div className="flex justify-between text-amber-300">
                      <span>Potențial Suplimentar din Stoc Disponibil:</span>
                      <span className="font-mono">-{eur(csrData.potential_additional_savings_eur)}</span>
                    </div>
                    <div className="flex justify-between border-t border-slate-700 pt-1 text-xs font-bold text-sky-300">
                      <span>CAPEX Net Rămas de Finanțat:</span>
                      <span className="font-mono">{eur(csrData.adjusted_net_capex_eur)}</span>
                    </div>
                  </div>

                  {/* Add New CSR Lot Form */}
                  {showAddCsrForm && (
                    <form
                      onSubmit={handleCreateCsrLot}
                      className="rounded-lg bg-slate-950/90 p-3 border border-amber-500/50 space-y-2.5 text-xs"
                    >
                      <div className="font-bold text-amber-300 uppercase tracking-wide text-[11px]">
                        Înregistrare Donație / Stoc CSR în Depozit (SQLite)
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Companie Donatoare *</label>
                          <input
                            type="text"
                            required
                            placeholder="ex: Dedeman / Holcim / Engie"
                            value={newLotForm.donor_company}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, donor_company: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">CUI / CIF Sponsor (Opțional)</label>
                          <input
                            type="text"
                            placeholder="ex: RO2816464"
                            value={newLotForm.donor_cui}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, donor_cui: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Categorie Deviz (BOM) *</label>
                          <select
                            value={newLotForm.material_category}
                            onChange={(e) => {
                              const cat = CSR_CATEGORIES.find((c) => c.value === e.target.value)
                              setNewLotForm((f) => ({
                                ...f,
                                material_category: e.target.value,
                                item_name: cat ? cat.label : f.item_name,
                                market_unit_value_eur: cat ? cat.defaultPrice : f.market_unit_value_eur,
                              }))
                            }}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs"
                          >
                            {CSR_CATEGORIES.map((c) => (
                              <option key={c.value} value={c.value}>{c.label} ({c.unit})</option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Oraș Depozit (Geocodare Auto) *</label>
                          <select
                            value={newLotForm.depot_city}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, depot_city: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs"
                          >
                            {ROMANIAN_DEPOT_CITIES.map((city) => (
                              <option key={city} value={city}>{city}</option>
                            ))}
                          </select>
                        </div>
                      </div>

                      <div>
                        <label className="block text-[10px] text-slate-400 mb-0.5">Specificație Tehnică Material *</label>
                        <input
                          type="text"
                          required
                          value={newLotForm.item_name}
                          onChange={(e) => setNewLotForm((f) => ({ ...f, item_name: e.target.value }))}
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs"
                        />
                      </div>

                      <div className="grid grid-cols-3 gap-2">
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Cantitate *</label>
                          <input
                            type="number"
                            step="0.1"
                            min="1"
                            required
                            value={newLotForm.quantity_available}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, quantity_available: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs font-mono"
                          />
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Valoare Unitară (EUR)</label>
                          <input
                            type="number"
                            step="0.1"
                            min="0.5"
                            required
                            value={newLotForm.market_unit_value_eur}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, market_unit_value_eur: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs font-mono"
                          />
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-0.5">Tarif Camion (EUR/km)</label>
                          <input
                            type="number"
                            step="0.05"
                            min="0.2"
                            required
                            value={newLotForm.freight_rate_eur_per_km}
                            onChange={(e) => setNewLotForm((f) => ({ ...f, freight_rate_eur_per_km: e.target.value }))}
                            className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-white text-xs font-mono"
                          />
                        </div>
                      </div>

                      <button
                        type="submit"
                        disabled={csrActionLoading}
                        className="w-full flex items-center justify-center gap-1.5 rounded bg-emerald-600 hover:bg-emerald-500 py-1.5 font-bold text-white transition disabled:opacity-50"
                      >
                        {csrActionLoading ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
                        Salvează Lot CSR în Baza de Date
                      </button>
                    </form>
                  )}

                  {/* UAT Engineering BOM Coverage Breakdown */}
                  {csrData.uat_bom_requirements && (
                    <div className="rounded-lg bg-slate-900/80 p-2.5 border border-slate-800 space-y-1.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Necesar Cantitativ Deviz (BOM) pentru {csrData.uat_name}
                      </div>
                      <div className="grid grid-cols-2 gap-1.5 text-[10px]">
                        {csrData.uat_bom_requirements.map((req) => {
                          const covPct = req.required_quantity > 0
                            ? Math.min(100, Math.round((req.allocated_quantity / req.required_quantity) * 100))
                            : 0
                          return (
                            <div key={req.material_category} className="rounded bg-slate-800/80 p-1.5 border border-slate-700/60">
                              <div className="flex justify-between text-slate-200 font-medium truncate">
                                <span className="truncate" title={req.label}>{req.label}</span>
                              </div>
                              <div className="flex justify-between font-mono text-[10px] mt-0.5">
                                <span className={covPct >= 100 ? 'text-emerald-400 font-bold' : 'text-amber-300'}>
                                  {req.allocated_quantity} / {req.required_quantity} {req.unit}
                                </span>
                                <span className="text-slate-400">{covPct}%</span>
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  )}

                  {/* Active CSR Allocations for this UAT */}
                  {csrData.allocations && csrData.allocations.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-bold text-emerald-400 flex items-center gap-1">
                        <CheckCircle2 size={13} /> Materiale CSR Rezervate &amp; Alocate UAT-ului
                      </div>
                      {csrData.allocations.map((alloc) => (
                        <div key={alloc.allocation_id} className="rounded-lg bg-emerald-950/40 p-2.5 border border-emerald-700/60 text-[11px] space-y-1">
                          <div className="flex justify-between font-semibold text-white">
                            <span>{alloc.item_name} ({alloc.quantity_allocated} {alloc.unit})</span>
                            <span className="text-emerald-300 font-mono">-{eur(alloc.net_capex_saving_eur)}</span>
                          </div>
                          <div className="flex items-center justify-between text-slate-300 text-[10px]">
                            <span>
                              Donator: <b>{alloc.donor_company}</b> · {alloc.road_distance_km} km ({alloc.num_trucks} camioane · Transport: {eur(alloc.logistics_cost_eur)})
                            </span>
                            <button
                              type="button"
                              disabled={csrActionLoading}
                              onClick={() => handleRevokeAllocation(alloc.allocation_id)}
                              className="flex items-center gap-1 rounded bg-red-900/70 hover:bg-red-800 px-2 py-0.5 text-[10px] font-semibold text-red-200 transition"
                            >
                              <RotateCcw size={10} /> Anulează
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Available CSR Warehouse Lots Matched to UAT Deficit */}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-bold text-slate-300">
                      Loturi Disponibile în Depozit Compatibile cu Devizul UAT ({csrData.matched_lots.length})
                    </div>
                    {csrData.matched_lots.length === 0 ? (
                      <div className="rounded-lg bg-slate-900/70 p-3 border border-dashed border-slate-700 text-center text-xs text-slate-400">
                        Niciun lot CSR în stoc pentru categoriile rămase neacoperite. Apăsați <b>«+ Adaugă Lot CSR»</b> pentru a înregistra un stoc real în baza de date SQLite.
                      </div>
                    ) : (
                      csrData.matched_lots.map((q) => (
                        <div key={q.lot.lot_id} className="rounded-lg bg-slate-800/80 p-2.5 border border-slate-700 text-[11px] space-y-1.5">
                          <div className="flex justify-between font-semibold text-white">
                            <span>{q.lot.item_name}</span>
                            <span className="text-emerald-400 font-mono font-bold">-{eur(q.net_capex_savings_eur)}</span>
                          </div>
                          <div className="text-slate-300 text-[10px] flex flex-wrap gap-x-3 gap-y-0.5">
                            <span>Donator: <b>{q.lot.donor_company}</b> ({q.lot.depot_city})</span>
                            <span>Stoc: <b>{q.lot.quantity_available} {q.lot.unit}</b></span>
                            <span>Utilizabil BOM UAT: <b>{q.usable_quantity} {q.lot.unit}</b></span>
                          </div>
                          <div className="flex items-center justify-between pt-1 border-t border-slate-700/60">
                            <span className="text-[10px] text-slate-400 flex items-center gap-1">
                              <Truck size={11} className="text-amber-400" />
                              {q.estimated_road_km} km rutier · {q.num_trucks} camion ({q.total_weight_tonnes} t) · Transport: {eur(q.logistics_transit_cost_eur)}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                disabled={csrActionLoading}
                                onClick={() => handleAllocateLot(q.lot.lot_id, q.usable_quantity)}
                                className="rounded bg-emerald-600 hover:bg-emerald-500 px-2.5 py-1 text-[10px] font-bold text-white transition"
                              >
                                Alocă {q.usable_quantity} {q.lot.unit}
                              </button>
                              <button
                                type="button"
                                title="Șterge lotul din baza de date"
                                disabled={csrActionLoading}
                                onClick={() => handleDeleteLot(q.lot.lot_id)}
                                className="rounded bg-slate-700 hover:bg-red-700 p-1 text-slate-300 hover:text-white transition"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ============================================================================
// MAIN APP
// ============================================================================

export default function App() {
  const [activeView, setActiveView] = useState('map') // 'map' | 'survey'
  const [surveyInitialUat, setSurveyInitialUat] = useState(null)
  const [basemap, setBasemap] = useState('dark')
  const [mapMetadata, setMapMetadata] = useState(null)
  const [filteredCount, setFilteredCount] = useState(null)
  const [dataQuality, setDataQuality] = useState(null)
  const [minRvi, setMinRvi] = useState(0)
  const [county, setCounty] = useState('')
  const [tier, setTier] = useState('')
  const [requireOffgrid, setRequireOffgrid] = useState(false)
  const [requireSanitation, setRequireSanitation] = useState(false)
  const [requireEducation, setRequireEducation] = useState(false)
  const [requireGeothermal, setRequireGeothermal] = useState(false)
  const [showGeothermal, setShowGeothermal] = useState(true)
  const [selected, setSelected] = useState(null)
  const [selectedUat, setSelectedUat] = useState(null)
  const [backendOk, setBackendOk] = useState(true)
  const [isCountyDrawerOpen, setIsCountyDrawerOpen] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const fetchJson = async (url) => {
      const response = await fetch(url, { signal: controller.signal })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      return response.json()
    }

    const loadMapMetadata = async () => {
      const [manifest, tiles] = await Promise.all([
        fetchJson('/api/v1/radar/geojson/counties'),
        fetchJson('/api/v1/tiles.json'),
      ])
      setMapMetadata({ ...manifest, tileCount: tiles.uat_count })
      setFilteredCount(manifest.uat_count)
      setDataQuality(manifest.data_quality || null)
      setBackendOk(true)
    }

    loadMapMetadata().catch((error) => {
      if (error.name !== 'AbortError') setBackendOk(false)
    })
    return () => controller.abort()
  }, [])

  const counties = mapMetadata?.counties || []

  useEffect(() => {
    if (!mapMetadata) return undefined
    const controller = new AbortController()
    const params = new URLSearchParams({
      min_rvi: String(minRvi),
      ...(county ? { county } : {}),
      ...(tier ? { priority_tier: tier } : {}),
      ...(requireOffgrid ? { require_offgrid: 'true' } : {}),
      ...(requireSanitation ? { require_sanitation: 'true' } : {}),
      ...(requireEducation ? { require_education_risk: 'true' } : {}),
      ...(requireGeothermal ? { has_geothermal: 'true' } : {}),
    })
    fetch(`/api/v1/radar/filter/count?${params}`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json()
      })
      .then((data) => setFilteredCount(data.count))
      .catch((error) => {
        if (error.name !== 'AbortError') setFilteredCount(null)
      })
    return () => controller.abort()
  }, [mapMetadata, minRvi, county, tier, requireOffgrid, requireSanitation, requireEducation, requireGeothermal])

  useEffect(() => {
    if (selected === null || selected === undefined) {
      setSelectedUat(null)
      return undefined
    }
    const controller = new AbortController()
    fetch(`/api/v1/tiles/properties/${selected}`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json()
      })
      .then((feature) => setSelectedUat(feature.properties))
      .catch((error) => {
        if (error.name !== 'AbortError') setSelectedUat(null)
      })
    return () => controller.abort()
  }, [selected])

  if (activeView === 'survey') {
    return (
      <FieldSurveyPWA
        initialUat={surveyInitialUat}
        onBackToMap={() => setActiveView('map')}
      />
    )
  }

  const activeBasemap = BASEMAPS[basemap] || BASEMAPS.dark

  const handlePromoteToProject = async (siruta) => {
    try {
      const res = await authRequest(`/api/v1/projects/promote-uat/${siruta}`, { method: 'POST' })
      if (res.ok) {
        setSelected(null)
        setActiveView('projects')
      }
    } catch (err) {
      console.error('Failed to promote UAT to project:', err)
    }
  }

  return (
    <div className="relative flex h-full flex-col bg-slate-950">
      <header className="z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900 px-5 py-2.5">
        <div className="flex items-center gap-3">
          <Radar className="text-orange-500" size={24} />
          <div>
            <h1 className="text-base font-bold text-white flex items-center gap-2">
              PSAN Radar &amp; EWB-RO Command Center
            </h1>
            <p className="text-[11px] text-slate-400">
              Ingineri Fără Frontiere România · GIS Decizional, Finanțare &amp; Operativ
            </p>
          </div>
        </div>

        {/* Tactical Workspace Navigation */}
        <nav className="flex items-center gap-1 bg-slate-950/80 p-1 rounded-xl border border-slate-800 shadow-inner">
          <button
            type="button"
            onClick={() => setActiveView('map')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
              activeView === 'map' ? 'bg-orange-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Radar size={14} /> GIS Radar
          </button>
          <button
            type="button"
            onClick={() => setActiveView('projects')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
              activeView === 'projects' ? 'bg-blue-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <FolderGit2 size={14} /> Proiecte EWB
          </button>
          <button
            type="button"
            onClick={() => setActiveView('funding')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
              activeView === 'funding' ? 'bg-purple-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Euro size={14} /> Hub Finanțare
          </button>
          <button
            type="button"
            onClick={() => setActiveView('knowhow')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
              activeView === 'knowhow' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <BookOpen size={14} /> Know-How &amp; Standarde
          </button>
          <button
            type="button"
            onClick={() => setActiveView('telemetry')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
              activeView === 'telemetry' ? 'bg-cyan-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Radio size={14} /> Telemetrie SCADA
          </button>
        </nav>

        <div className="flex items-center gap-2">
          {!backendOk && (
            <span className="flex items-center gap-1 rounded bg-amber-900/60 px-2.5 py-1 text-xs text-amber-200">
              <AlertTriangle size={14} /> Offline demo data
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              setSurveyInitialUat(null)
              setActiveView('survey')
            }}
            className="flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-1.5 text-xs font-semibold text-white transition shadow"
          >
            <ClipboardCheck size={14} className="text-orange-400" /> Audit Teren PWA
          </button>
        </div>
      </header>

      {/* Standalone Workspace Views */}
      {activeView === 'projects' && (
        <div className="flex-1 overflow-hidden">
          <ProjectsPipelineView apiBaseUrl="" onNavigateToRadar={() => setActiveView('map')} />
        </div>
      )}

      {activeView === 'funding' && (
        <div className="flex-1 overflow-hidden">
          <FundingHubView apiBaseUrl="" />
        </div>
      )}

      {activeView === 'knowhow' && (
        <div className="flex-1 overflow-hidden">
          <KnowHowLibraryView apiBaseUrl="" />
        </div>
      )}

      {activeView === 'telemetry' && (
        <div className="flex-1 overflow-hidden">
          <TelemetryCockpitView apiBaseUrl="" />
        </div>
      )}

      {/* GIS Radar Workspace */}
      {activeView === 'map' && (
        <>


      <div className="z-20 flex flex-wrap items-center gap-4 border-b border-slate-800 bg-slate-900/95 px-5 py-2.5">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-200">
          <Filter size={16} className="text-orange-400" />
          <label className="flex items-center gap-2">
            <span className="min-w-[4.5rem] font-semibold text-white">RVI ≥ {minRvi}</span>
            <input
              type="range"
              min="0"
              max="100"
              value={minRvi}
              onChange={(e) => setMinRvi(Number(e.target.value))}
              className="rvi-slider align-middle accent-orange-500"
            />
          </label>
        </div>

        <select
          aria-label="County Filter"
          value={county}
          onChange={(e) => setCounty(e.target.value)}
          className="rounded-lg bg-slate-800 px-2.5 py-1 text-sm font-medium text-white border border-slate-600 focus:border-sky-400 focus:outline-none"
        >
          <option value="">Toate județele (County)</option>
          {counties.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>

        <select
          aria-label="Priority Tier Filter"
          value={tier}
          onChange={(e) => setTier(e.target.value)}
          className="rounded-lg bg-slate-800 px-2.5 py-1 text-sm font-medium text-white border border-slate-600 focus:border-sky-400 focus:outline-none"
        >
          <option value="">Toate nivelurile</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MODERATE">MODERATE</option>
        </select>

        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setRequireOffgrid((v) => !v)}
            className={`rounded-full px-3 py-1 font-semibold transition border ${
              requireOffgrid
                ? 'bg-amber-500 text-slate-950 border-amber-300 shadow-md shadow-amber-500/20'
                : 'bg-slate-800 text-slate-200 border-slate-600 hover:border-slate-400'
            }`}
          >
            ⚡ Off-Grid ≥50%
          </button>
          <button
            type="button"
            onClick={() => setRequireSanitation((v) => !v)}
            className={`rounded-full px-3 py-1 font-semibold transition border ${
              requireSanitation
                ? 'bg-sky-500 text-slate-950 border-sky-300 shadow-md shadow-sky-500/20'
                : 'bg-slate-800 text-slate-200 border-slate-600 hover:border-slate-400'
            }`}
          >
            💧 Fără Canalizare ≥50%
          </button>
          <button
            type="button"
            onClick={() => setRequireEducation((v) => !v)}
            className={`rounded-full px-3 py-1 font-semibold transition border ${
              requireEducation
                ? 'bg-purple-500 text-white border-purple-300 shadow-md shadow-purple-500/20'
                : 'bg-slate-800 text-slate-200 border-slate-600 hover:border-slate-400'
            }`}
          >
            🎓 Risc Școlar ≥50%
          </button>
          <button
            type="button"
            onClick={() => setRequireGeothermal((v) => !v)}
            className={`rounded-full px-3 py-1 font-semibold transition border ${
              requireGeothermal
                ? 'bg-rose-500 text-white border-rose-300 shadow-md shadow-rose-500/20'
                : 'bg-slate-800 text-slate-200 border-slate-600 hover:border-slate-400'
            }`}
          >
            ♨️ Geotermal
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setIsCountyDrawerOpen(true)}
            className="flex items-center gap-1.5 rounded-lg bg-orange-600/90 hover:bg-orange-500 px-3 py-1 text-xs font-bold text-white transition shadow border border-orange-400/30"
            title="Deschide panoul de diagnoză comparativă și rapoarte județene"
          >
            <BarChart3 size={14} /> {county ? `Raport ${county}` : 'Rapoarte Județene'}
          </button>
          <a
            href={`/api/v1/radar/export/csv?${new URLSearchParams({
              ...(county ? { county } : {}),
              ...(tier ? { priority_tier: tier } : {}),
              ...(minRvi > 0 ? { min_rvi: String(minRvi) } : {}),
              ...(requireOffgrid ? { require_offgrid: 'true' } : {}),
              ...(requireSanitation ? { require_sanitation: 'true' } : {}),
              ...(requireEducation ? { require_education_risk: 'true' } : {}),
              ...(requireGeothermal ? { has_geothermal: 'true' } : {}),
            }).toString()}`}
            download
            className="flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-2.5 py-1 text-xs font-semibold text-white transition shadow"
            title="Descarcă selecția curentă filtrată ca fișier CSV compatibil Excel"
          >
            <FileSpreadsheet size={13} className="text-emerald-400" /> Export CSV
          </a>
        </div>

        <span className="ml-auto rounded-full border border-emerald-500/40 bg-emerald-950/70 px-3 py-1 text-xs font-bold text-emerald-300">
          {mapMetadata && filteredCount !== null
            ? `${filteredCount.toLocaleString('ro-RO')} / ${mapMetadata.uat_count.toLocaleString('ro-RO')} UAT-uri · ${dataQuality?.assessment_coverage?.available_uat_count.toLocaleString('ro-RO') || 0} cu evaluare (${dataQuality?.assessment_coverage?.percentage || 0}%)`
            : '…'}
        </span>
      </div>

      <div className="relative flex-1">
        <UatMap
          totalUatCount={mapMetadata?.uat_count || 0}
          showGeothermal={showGeothermal}
          basemap={basemap}
          attribution={activeBasemap.attribution}
          county={county}
          tier={tier}
          minRvi={minRvi}
          requireOffgrid={requireOffgrid}
          requireSanitation={requireSanitation}
          requireEducation={requireEducation}
          requireGeothermal={requireGeothermal}
          selectedSiruta={selected}
          onSelect={setSelected}
        />

        {/* Corner Basemap & Layer Switcher */}
        <div className="pointer-events-auto absolute left-14 top-3 z-10 flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/85 p-1 text-[11px] text-slate-200 shadow-xl backdrop-blur-md">
          <Layers size={13} className="ml-1.5 mr-1 text-sky-400" />
          {Object.entries(BASEMAPS).map(([key, cfg]) => (
            <button
              key={key}
              type="button"
              onClick={() => setBasemap(key)}
              className={`rounded px-2 py-1 font-semibold transition ${
                basemap === key ? 'bg-sky-600 text-white shadow' : 'text-slate-400 hover:text-white'
              }`}
            >
              {cfg.label}
            </button>
          ))}
          <div className="h-4 w-[1px] bg-slate-700 mx-0.5" />
          <button
            type="button"
            onClick={() => setShowGeothermal((v) => !v)}
            className={`rounded px-2 py-1 font-semibold transition flex items-center gap-1 ${
              showGeothermal ? 'bg-rose-600 text-white shadow' : 'text-slate-400 hover:text-white'
            }`}
            title="Afișează/Ascunde perimetrele de licență geotermală ANRM"
          >
            ♨️ Geotermal
          </button>
        </div>

        <LiveTelemetryWidget selectedSiruta={selected} />

        {selected && (
          <DossierPanel
            siruta={selected}
            uatPreview={selectedUat}
            onClose={() => setSelected(null)}
            onPromoteToProject={handlePromoteToProject}
            onStartSurvey={(uatProfile) => {
              setSurveyInitialUat(uatProfile)
              setActiveView('survey')
            }}
          />
        )}

        <CountyReportingDrawer
          isOpen={isCountyDrawerOpen}
          onClose={() => setIsCountyDrawerOpen(false)}
          initialCounty={county}
          onSelectUat={(siruta) => {
            setSelected(siruta)
            setIsCountyDrawerOpen(false)
          }}
          onFilterCounty={(c) => {
            setCounty(c)
          }}
        />
      </div>
      </>
      )}
    </div>
  )
}
