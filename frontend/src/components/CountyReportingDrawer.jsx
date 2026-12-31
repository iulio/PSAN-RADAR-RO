import React, { useState, useEffect, useMemo } from 'react'
import {
  X,
  FileDown,
  FileSpreadsheet,
  Download,
  Search,
  ArrowUpDown,
  Building2,
  Droplets,
  Zap,
  GraduationCap,
  ShieldCheck,
  ChevronRight,
  ExternalLink,
  MapPin,
  AlertTriangle,
  Loader2,
  BarChart3,
  Layers
} from 'lucide-react'

export default function CountyReportingDrawer({
  isOpen,
  onClose,
  initialCounty = '',
  onSelectUat,
  onFilterCounty,
}) {
  const [summariesData, setSummariesData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedCounty, setSelectedCounty] = useState(initialCounty)
  const [search, setSearch] = useState('')
  const [sortBy, setSortBy] = useState('critical_desc') // 'critical_desc' | 'rvi_desc' | 'offgrid_desc' | 'sanitation_desc' | 'name_asc'

  useEffect(() => {
    if (initialCounty) {
      setSelectedCounty(initialCounty)
    }
  }, [initialCounty])

  useEffect(() => {
    if (!isOpen) return
    setLoading(true)
    setError(null)
    fetch('/api/v1/radar/counties/summary')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then((data) => {
        setSummariesData(data)
      })
      .catch((err) => {
        setError(err.message)
      })
      .finally(() => {
        setLoading(false)
      })
  }, [isOpen])

  const countiesList = useMemo(() => {
    if (!summariesData?.counties) return []
    let list = [...summariesData.counties]

    if (search.trim()) {
      const q = search.trim().toLowerCase()
      list = list.filter((c) => c.county.toLowerCase().includes(q))
    }

    list.sort((a, b) => {
      if (sortBy === 'critical_desc') {
        if (b.critical_count !== a.critical_count) return b.critical_count - a.critical_count
        return (b.avg_rvi_score || 0) - (a.avg_rvi_score || 0)
      }
      if (sortBy === 'rvi_desc') {
        return (b.avg_rvi_score || 0) - (a.avg_rvi_score || 0)
      }
      if (sortBy === 'offgrid_desc') {
        return (b.avg_offgrid_pct || 0) - (a.avg_offgrid_pct || 0)
      }
      if (sortBy === 'sanitation_desc') {
        return (b.avg_sanitation_pct || 0) - (a.avg_sanitation_pct || 0)
      }
      if (sortBy === 'name_asc') {
        return a.county.localeCompare(b.county, 'ro')
      }
      return 0
    })

    return list
  }, [summariesData, search, sortBy])

  const activeCountySummary = useMemo(() => {
    if (!summariesData?.counties || !selectedCounty) return null
    return (
      summariesData.counties.find(
        (c) => c.county.toLowerCase() === selectedCounty.toLowerCase()
      ) || null
    )
  }, [summariesData, selectedCounty])

  if (!isOpen) return null

  return (
    <div
      role="dialog"
      aria-label="Diagnoză Județeană și Export"
      className="fixed inset-y-0 right-0 z-30 flex w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-900/98 p-5 shadow-2xl backdrop-blur-md transition-all"
    >
      {/* Header */}
      <div className="mb-4 flex items-center justify-between border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg bg-orange-600/20 p-2 text-orange-400 border border-orange-500/30">
            <BarChart3 size={20} />
          </div>
          <div>
            <h2 className="text-base font-bold text-white">
              Diagnoză Județeană &amp; Export GIS
            </h2>
            <p className="text-xs text-slate-400">
              Analiză comparativă la nivel de județ, clasament comunitar &amp; rapoarte de decizie
            </p>
          </div>
        </div>
        <button
          type="button"
          aria-label="Închide panoul de raportare"
          onClick={onClose}
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white transition"
        >
          <X size={18} />
        </button>
      </div>

      {/* National Overview KPI Strip */}
      {summariesData && (
        <div className="mb-4 grid grid-cols-4 gap-2 text-center text-xs">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
            <span className="block text-[10px] uppercase font-semibold text-slate-400">Județe</span>
            <span className="text-sm font-bold text-white">{summariesData.total_counties}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
            <span className="block text-[10px] uppercase font-semibold text-slate-400">Total UAT-uri</span>
            <span className="text-sm font-bold text-sky-400">{summariesData.total_national_uats.toLocaleString('ro-RO')}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
            <span className="block text-[10px] uppercase font-semibold text-slate-400">UAT Evaluate</span>
            <span className="text-sm font-bold text-emerald-400">{summariesData.total_assessed_uats.toLocaleString('ro-RO')} ({summariesData.national_coverage_pct}%)</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2 flex flex-col justify-center items-center">
            <a
              href="/api/v1/radar/export/csv"
              download
              className="flex items-center gap-1 text-[11px] font-bold text-orange-400 hover:text-orange-300 transition"
              title="Descarcă întregul set național ca fișier CSV compatibil Excel"
            >
              <FileSpreadsheet size={13} /> Export Național
            </a>
          </div>
        </div>
      )}

      {/* Main Drawer Content Area */}
      <div className="flex-1 overflow-y-auto space-y-4 pr-1">
        {loading && (
          <div className="flex flex-col items-center justify-center py-16 text-slate-400">
            <Loader2 className="animate-spin text-orange-500 mb-2" size={28} />
            <span className="text-xs">Se calculează agregările județene...</span>
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-800 bg-red-950/50 p-4 text-xs text-red-300 flex items-center gap-2">
            <AlertTriangle size={18} />
            <span>Eroare la încărcarea datelor județene: {error}</span>
          </div>
        )}

        {!loading && !error && (
          <>
            {/* Detailed View of Selected County if chosen */}
            {activeCountySummary && (
              <div className="rounded-xl border border-orange-500/40 bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950 p-4 shadow-lg space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-orange-400">
                      Județ Selectat
                    </span>
                    <h3 className="text-lg font-bold text-white flex items-center gap-2">
                      {activeCountySummary.county}
                      <span className="text-xs font-normal text-slate-400">
                        ({activeCountySummary.assessed_uats} / {activeCountySummary.total_uats} UAT-uri evaluate · {activeCountySummary.coverage_pct}%)
                      </span>
                    </h3>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {onFilterCounty && (
                      <button
                        type="button"
                        onClick={() => onFilterCounty(activeCountySummary.county)}
                        className="flex items-center gap-1 rounded bg-slate-800 hover:bg-slate-700 px-2.5 py-1 text-xs font-semibold text-slate-200 transition border border-slate-700"
                        title="Filtrează harta pe acest județ"
                      >
                        <MapPin size={12} className="text-sky-400" /> Vezi pe hartă
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setSelectedCounty('')}
                      className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                      title="Reîntoarcere la lista tuturor județelor"
                    >
                      <X size={14} />
                    </button>
                  </div>
                </div>

                {/* Key Statistics Grid for Selected County */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-900/90 p-2.5 border border-slate-800">
                    <span className="text-[10px] text-slate-400 block">RVI Mediu</span>
                    <span className="text-base font-bold text-white">
                      {activeCountySummary.avg_rvi_score !== null ? `${activeCountySummary.avg_rvi_score.toFixed(1)} / 100` : 'Nedisponibil'}
                    </span>
                    <span className="text-[10px] text-slate-500 block">
                      {activeCountySummary.critical_count} CRITICAL · {activeCountySummary.high_count} HIGH
                    </span>
                  </div>

                  <div className="rounded-lg bg-slate-900/90 p-2.5 border border-slate-800">
                    <span className="text-[10px] text-slate-400 block flex items-center gap-1">
                      <Droplets size={11} className="text-sky-400" /> Deficit Canalizare
                    </span>
                    <span className="text-base font-bold text-sky-400">
                      {activeCountySummary.avg_sanitation_pct !== null ? `${activeCountySummary.avg_sanitation_pct}%` : 'n/d'}
                    </span>
                    <span className="text-[10px] text-slate-500 block">medie rurală</span>
                  </div>

                  <div className="rounded-lg bg-slate-900/90 p-2.5 border border-slate-800">
                    <span className="text-[10px] text-slate-400 block flex items-center gap-1">
                      <Zap size={11} className="text-amber-400" /> Deficit Off-Grid
                    </span>
                    <span className="text-base font-bold text-amber-400">
                      {activeCountySummary.avg_offgrid_pct !== null ? `${activeCountySummary.avg_offgrid_pct}%` : 'n/d'}
                    </span>
                    <span className="text-[10px] text-slate-500 block">medie rurală</span>
                  </div>

                  <div className="rounded-lg bg-slate-900/90 p-2.5 border border-slate-800">
                    <span className="text-[10px] text-slate-400 block flex items-center gap-1">
                      <GraduationCap size={11} className="text-purple-400" /> Risc Educațional
                    </span>
                    <span className="text-base font-bold text-purple-400">
                      {activeCountySummary.avg_education_risk_pct !== null ? `${activeCountySummary.avg_education_risk_pct}%` : 'n/d'}
                    </span>
                    <span className="text-[10px] text-slate-500 block">medie rurală</span>
                  </div>
                </div>

                {/* Top Critical / Vulnerable UATs in County */}
                {activeCountySummary.top_vulnerable_uats?.length > 0 && (
                  <div className="space-y-1.5 pt-1">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                      Comunități Rurale Prioritare ({activeCountySummary.county})
                    </h4>
                    <div className="divide-y divide-slate-800/80 rounded-lg border border-slate-800 bg-slate-950/70 text-xs">
                      {activeCountySummary.top_vulnerable_uats.map((u) => (
                        <div key={u.siruta} className="flex items-center justify-between p-2 hover:bg-slate-800/40 transition">
                          <div>
                            <span className="font-semibold text-white block">
                              {u.uat_name} <span className="text-[10px] text-slate-500 font-mono">#{u.siruta}</span>
                            </span>
                            <span className="text-[10px] text-slate-400 flex items-center gap-2">
                              <span>Canalizare: {u.sanitation_deficit_pct !== null ? `${u.sanitation_deficit_pct}%` : 'n/d'}</span>
                              <span>Off-Grid: {u.offgrid_pct !== null ? `${u.offgrid_pct}%` : 'n/d'}</span>
                              <span>Risc Școală: {u.education_risk_pct !== null ? `${u.education_risk_pct}%` : 'n/d'}</span>
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold text-white ${
                              u.priority_tier === 'CRITICAL' ? 'bg-red-600' : u.priority_tier === 'HIGH' ? 'bg-orange-600' : 'bg-yellow-600'
                            }`}>
                              RVI {u.rvi_score?.toFixed(1)}
                            </span>
                            {onSelectUat && (
                              <button
                                type="button"
                                onClick={() => onSelectUat(u.siruta)}
                                className="rounded bg-slate-800 hover:bg-orange-600 px-2 py-1 text-[10px] font-semibold text-white transition"
                                title="Deschide dosarul complet al acestui UAT"
                              >
                                Dosar UAT
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Direct Action Export Buttons for Selected County */}
                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800/80">
                  <a
                    href={`/api/v1/radar/county/${encodeURIComponent(activeCountySummary.county)}/export-pdf`}
                    download
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-orange-600 hover:bg-orange-500 px-3 py-2 text-xs font-bold text-white shadow transition"
                  >
                    <FileDown size={14} /> Fișă de Diagnoză Județeană (PDF)
                  </a>
                  <a
                    href={`/api/v1/radar/export/csv?county=${encodeURIComponent(activeCountySummary.county)}`}
                    download
                    className="flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 hover:text-white transition"
                  >
                    <FileSpreadsheet size={14} className="text-emerald-400" /> Date UAT (CSV)
                  </a>
                  <a
                    href={`/api/v1/radar/county/${encodeURIComponent(activeCountySummary.county)}/export-geojson`}
                    download
                    className="flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 hover:text-white transition"
                  >
                    <Download size={14} className="text-sky-400" /> GeoJSON
                  </a>
                </div>
              </div>
            )}

            {/* County Comparative Table & Search Filter */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  Comparație Națională ({countiesList.length} Județe)
                </h3>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search className="absolute left-2.5 top-2 text-slate-500" size={13} />
                    <input
                      type="text"
                      placeholder="Caută județ..."
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      className="rounded-lg border border-slate-800 bg-slate-950 py-1 pl-8 pr-2.5 text-xs text-white placeholder-slate-500 focus:border-orange-500 focus:outline-none"
                    />
                  </div>
                  <select
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value)}
                    className="rounded-lg border border-slate-800 bg-slate-950 py-1 px-2 text-xs text-slate-200 focus:border-orange-500 focus:outline-none"
                    aria-label="Sortează județele"
                  >
                    <option value="critical_desc">Sort: Comune Critice</option>
                    <option value="rvi_desc">Sort: Scor RVI Descrescător</option>
                    <option value="offgrid_desc">Sort: Deficit Off-Grid</option>
                    <option value="sanitation_desc">Sort: Deficit Canalizare</option>
                    <option value="name_asc">Sort: Alfabetic (A-Z)</option>
                  </select>
                </div>
              </div>

              {/* County Cards List */}
              <div className="space-y-2">
                {countiesList.map((c) => {
                  const isSelected = selectedCounty.toLowerCase() === c.county.toLowerCase()
                  return (
                    <div
                      key={c.county}
                      className={`rounded-lg border p-3 transition cursor-pointer ${
                        isSelected
                          ? 'border-orange-500/80 bg-orange-950/20 shadow-md'
                          : 'border-slate-800 bg-slate-950/70 hover:border-slate-700 hover:bg-slate-850'
                      }`}
                      onClick={() => setSelectedCounty(c.county)}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-white text-sm">{c.county}</span>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
                            {c.total_uats} UAT-uri
                          </span>
                          {c.coverage_pct < 100 && (
                            <span className="text-[10px] text-slate-500">
                              ({c.coverage_pct}% evaluat)
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2">
                          {c.critical_count > 0 && (
                            <span className="rounded bg-red-950/80 border border-red-800 px-2 py-0.5 text-[10px] font-bold text-red-300">
                              {c.critical_count} CRITICAL
                            </span>
                          )}
                          {c.high_count > 0 && (
                            <span className="rounded bg-orange-950/80 border border-orange-800 px-2 py-0.5 text-[10px] font-bold text-orange-300">
                              {c.high_count} HIGH
                            </span>
                          )}
                          <span className="font-bold text-white text-xs ml-1">
                            {c.avg_rvi_score !== null ? `RVI ${c.avg_rvi_score.toFixed(1)}` : 'Fără evaluare'}
                          </span>
                        </div>
                      </div>

                      {/* Deficit metrics summary bar */}
                      <div className="mt-2.5 grid grid-cols-3 gap-2 border-t border-slate-800/60 pt-2 text-[11px] text-slate-400">
                        <div>
                          <span className="text-slate-500 block text-[9px] uppercase">Apă/Canal</span>
                          <span className="font-medium text-slate-300">
                            {c.avg_sanitation_pct !== null ? `${c.avg_sanitation_pct}%` : 'n/d'}
                          </span>
                        </div>
                        <div>
                          <span className="text-slate-500 block text-[9px] uppercase">Off-Grid</span>
                          <span className="font-medium text-slate-300">
                            {c.avg_offgrid_pct !== null ? `${c.avg_offgrid_pct}%` : 'n/d'}
                          </span>
                        </div>
                        <div>
                          <span className="text-slate-500 block text-[9px] uppercase">Risc Abandon</span>
                          <span className="font-medium text-slate-300">
                            {c.avg_education_risk_pct !== null ? `${c.avg_education_risk_pct}%` : 'n/d'}
                          </span>
                        </div>
                      </div>

                      {/* Quick export shortcuts */}
                      <div className="mt-2.5 flex items-center justify-between border-t border-slate-800/40 pt-2 text-[10px]">
                        <span className="text-orange-400 hover:underline flex items-center gap-1">
                          Vezi detalii județene <ChevronRight size={11} />
                        </span>
                        <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                          <a
                            href={`/api/v1/radar/county/${encodeURIComponent(c.county)}/export-pdf`}
                            download
                            className="text-slate-400 hover:text-white flex items-center gap-1 transition"
                            title="Descarcă Fișă Județeană (PDF)"
                          >
                            <FileDown size={11} className="text-orange-400" /> PDF
                          </a>
                          <a
                            href={`/api/v1/radar/export/csv?county=${encodeURIComponent(c.county)}`}
                            download
                            className="text-slate-400 hover:text-white flex items-center gap-1 transition"
                            title="Descarcă Date UAT (CSV)"
                          >
                            <FileSpreadsheet size={11} className="text-emerald-400" /> CSV
                          </a>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
