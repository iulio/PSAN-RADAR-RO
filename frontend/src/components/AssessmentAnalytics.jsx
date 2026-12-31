import { useEffect, useState } from 'react'
import { BarChart3, History, Plus } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const INDICATORS = [
  ['rvi_score', 'RVI'],
  ['i_sanitation', 'Sanitare'],
  ['i_energy', 'Energie'],
  ['i_education', 'Educație'],
  ['i_marginalization', 'Marginalizare'],
]

async function fetchJson(url) {
  const response = await fetch(url)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.detail?.message || body?.detail || `HTTP ${response.status}`)
  }
  return response.json()
}

export default function AssessmentAnalytics({ siruta }) {
  const [peers, setPeers] = useState('')
  const [comparison, setComparison] = useState(null)
  const [history, setHistory] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    setComparison(null)
    setHistory(null)
    setError(null)
    fetchJson(`/api/v1/radar/uat/${siruta}/history`)
      .then(setHistory)
      .catch((cause) => setError(cause.message))
  }, [siruta])

  const compare = async () => {
    const ids = [...new Set([Number(siruta), ...peers.split(/[\s,;]+/).map(Number).filter(Number.isInteger)])]
      .filter((id) => id > 0)
      .slice(0, 5)
    setError(null)
    try {
      setComparison(await fetchJson(`/api/v1/radar/compare?${ids.map((id) => `siruta=${id}`).join('&')}`))
    } catch (cause) {
      setError(cause.message)
    }
  }

  return (
    <section className="space-y-3 rounded-lg border border-slate-700 bg-slate-950/40 p-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
        <BarChart3 size={16} className="text-sky-400" /> Comparare și istoric oficial
      </h3>
      <div className="flex gap-2">
        <label className="sr-only" htmlFor={`compare-${siruta}`}>SIRUTA pentru comparație</label>
        <input
          id={`compare-${siruta}`}
          value={peers}
          onChange={(event) => setPeers(event.target.value)}
          placeholder="SIRUTA, separate prin virgulă"
          className="min-w-0 flex-1 rounded border border-slate-600 bg-slate-900 px-2 py-1.5 text-xs text-white"
        />
        <button type="button" onClick={compare} className="flex items-center gap-1 rounded bg-sky-700 px-2 py-1 text-xs text-white hover:bg-sky-600">
          <Plus size={13} /> Compară
        </button>
      </div>
      {error && <p role="alert" className="text-xs text-amber-300">{error}</p>}
      {comparison?.uats?.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[390px] text-left text-[11px]">
            <thead className="text-slate-400">
              <tr><th className="py-1">UAT</th>{INDICATORS.map(([, label]) => <th key={label}>{label}</th>)}</tr>
            </thead>
            <tbody>
              {comparison.uats.map((uat) => (
                <tr key={uat.siruta} className="border-t border-slate-800 text-slate-200">
                  <td className="max-w-28 truncate py-1 pr-2" title={uat.uat_name}>{uat.uat_name}</td>
                  {INDICATORS.map(([key]) => <td key={key}>{uat[key] ?? 'N/A'}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <h4 className="flex items-center gap-1.5 pt-1 text-xs font-medium text-slate-300"><History size={13} /> Versiuni de evaluare</h4>
      {history?.observations?.length ? (
        <div className="h-44 w-full" aria-label="Evoluția RVI">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history.observations.map((entry, index) => ({ ...entry, label: entry.observed_at?.slice(0, 10) || `Obs. ${index + 1}` }))}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
              <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #475569' }} />
              <Line type="monotone" dataKey="rvi_score" name="RVI" stroke="#38bdf8" connectNulls={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="text-xs text-slate-400">Nu există încă versiuni înregistrate pentru acest UAT.</p>
      )}
    </section>
  )
}
