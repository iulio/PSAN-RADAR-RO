import React, { useState, useEffect } from 'react';
import {
  Euro,
  FileCheck2,
  Calculator,
  FileSpreadsheet,
  Award,
  TrendingUp,
  Clock,
  CheckCircle,
  AlertCircle,
  Plus,
  RefreshCw,
  Search,
  ExternalLink,
  ChevronRight,
  ShieldCheck,
  Building,
  Edit2,
  Trash2,
  X,
  Download
} from 'lucide-react';

const PROGRAMMES = [
  { key: 'PoIDS', name: 'Programul Incluziune și Demnitate Socială 2021-2027', icon: '🇪🇺', color: 'from-blue-600 to-indigo-700' },
  { key: 'Fondul pentru Modernizare', name: 'Fondul pentru Modernizare — Tranziție Justă & Off-Grid', icon: '⚡', color: 'from-amber-600 to-yellow-700' },
  { key: 'AFIR Fitodepurare', name: 'AFIR — DR-27 Epurare & Canalizare Rurală Mică', icon: '💧', color: 'from-cyan-600 to-blue-700' },
  { key: 'PNRAS', name: 'PNRAS — Abandon Școlar & Hub-uri EduPod', icon: '🎒', color: 'from-emerald-600 to-teal-700' },
  { key: 'Programul Regional', name: 'Programele Regionale 2021-2027 (ADR)', icon: '🏛️', color: 'from-purple-600 to-pink-700' },
];

export default function FundingHubView({ apiBaseUrl = '' }) {
  const [activeTab, setActiveTab] = useState('grants'); // 'grants' | 'opportunities' | 'simulator' | 'deviz'
  const [grants, setGrants] = useState([]);
  const [projects, setProjects] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [opportunities, setOpportunities] = useState([]);
  const [opportunitiesLoading, setOpportunitiesLoading] = useState(false);
  const [opportunitiesCheckedAt, setOpportunitiesCheckedAt] = useState(null);
  const [opportunitiesCacheState, setOpportunitiesCacheState] = useState(null);
  const [opportunitiesError, setOpportunitiesError] = useState('');
  const [opportunitySearch, setOpportunitySearch] = useState('');
  const [opportunityProgrammeFilter, setOpportunityProgrammeFilter] = useState('');
  const [sirutaForDraft, setSirutaForDraft] = useState('');
  const [generatingOpportunity, setGeneratingOpportunity] = useState(null);
  const [opportunityDraft, setOpportunityDraft] = useState(null);
  const [opportunityDraftError, setOpportunityDraftError] = useState('');

  // Grant Modal
  const [showGrantModal, setShowGrantModal] = useState(false);
  const [editingGrant, setEditingGrant] = useState(null);
  const [grantForm, setGrantForm] = useState({
    project_id: '',
    programme_key: 'PoIDS',
    call_code: '',
    managing_authority: 'MIPE — AM PoIDS',
    status: 'DRAFTING',
    grant_amount_eur: 45000,
    uat_cofinancing_eur: 1000,
    csr_matching_eur: 10000,
    etf_score: 90.0,
    submission_deadline: '',
    mysmis_code: '',
  });

  // ETF Simulator Interactive State
  const [etfCriteria, setEtfCriteria] = useState({
    vulnerability: 28, // max 30 (RVI > 75)
    engineeringSolution: 24, // max 25 (Standarde SR EN 62124 / NTPA)
    partnershipReadiness: 18, // max 20 (Parteneriat semnat UAT + cadastru)
    dnshGreen: 14, // max 15 (DNSH 6 obiective + circularitate)
    budgetEfficiency: 9, // max 10 (CSR matching > 15% co-finanțare)
  });

  const fetchFundingData = async () => {
    try {
      setLoading(true);
      const [grantsRes, statsRes, projRes] = await Promise.all([
        fetch(`${apiBaseUrl}/api/v1/funding/grants`),
        fetch(`${apiBaseUrl}/api/v1/funding/stats`),
        fetch(`${apiBaseUrl}/api/v1/projects`),
      ]);

      if (grantsRes.ok) setGrants(await grantsRes.json());
      if (statsRes.ok) setStats(await statsRes.json());
      if (projRes.ok) setProjects(await projRes.json());
    } catch (err) {
      console.error('Failed to load funding data:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchOpportunities = async (forceRefresh = false) => {
    setOpportunitiesLoading(true);
    setOpportunitiesError('');
    try {
      const response = await fetch(
        `${apiBaseUrl}/api/v1/funding/opportunities${forceRefresh ? '?refresh=true' : ''}`
      );
      if (!response.ok) throw new Error(`Scanner request failed (${response.status}).`);
      const data = await response.json();
      setOpportunities(data.calls || []);
      setOpportunitiesCheckedAt(data.checked_at || null);
      setOpportunitiesCacheState(data.cache_state || 'offline');
      if (data.error) setOpportunitiesError(data.error);
    } catch (error) {
      setOpportunitiesCacheState(opportunities.length ? 'stale' : 'offline');
      setOpportunitiesError(
        opportunities.length
          ? 'Verificarea portalului a eșuat; rezultatele afișate nu au putut fi reconfirmate.'
          : 'Portalul oficial nu este disponibil, iar lista nu a putut fi actualizată.'
      );
    } finally {
      setOpportunitiesLoading(false);
    }
  };

  useEffect(() => {
    fetchFundingData();
    fetchOpportunities();
  }, []);

  const generateOpportunityDraft = async (opportunity) => {
    if (!opportunity.supported_programme_key || !/^\d{1,6}$/.test(sirutaForDraft)) return;
    setGeneratingOpportunity(opportunity.official_url);
    setOpportunityDraft(null);
    setOpportunityDraftError('');
    try {
      const params = new URLSearchParams({ funding_line: opportunity.supported_programme_key });
      const response = await fetch(
        `${apiBaseUrl}/api/v1/radar/uat/${sirutaForDraft}/grant-narrative?${params}`,
        { method: 'POST' }
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status}).`);
      }
      setOpportunityDraft({ title: opportunity.title, programme: opportunity.supported_programme_key, data });
    } catch (error) {
      setOpportunityDraftError(error.message || 'Nu s-a putut genera draftul.');
    } finally {
      setGeneratingOpportunity(null);
    }
  };

  const handleSaveGrant = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        ...grantForm,
        grant_amount_eur: parseFloat(grantForm.grant_amount_eur) || 0,
        uat_cofinancing_eur: parseFloat(grantForm.uat_cofinancing_eur) || 0,
        csr_matching_eur: parseFloat(grantForm.csr_matching_eur) || 0,
        etf_score: parseFloat(grantForm.etf_score) || 85.0,
      };

      const url = editingGrant
        ? `${apiBaseUrl}/api/v1/funding/grants/${editingGrant.grant_id}`
        : `${apiBaseUrl}/api/v1/funding/grants`;
      const method = editingGrant ? 'PUT' : 'POST';

      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (res.ok) {
        setShowGrantModal(false);
        setEditingGrant(null);
        await fetchFundingData();
      }
    } catch (err) {
      console.error('Failed to save grant:', err);
    }
  };

  const handleDeleteGrant = async (grantId) => {
    if (!window.confirm(`Confirmi ștergerea cererii de finanțare ${grantId}?`)) return;
    try {
      const res = await fetch(`${apiBaseUrl}/api/v1/funding/grants/${grantId}`, { method: 'DELETE' });
      if (res.ok) await fetchFundingData();
    } catch (err) {
      console.error('Failed to delete grant:', err);
    }
  };

  // ETF Total Score Calculation
  const totalEtfScore = Object.values(etfCriteria).reduce((a, b) => a + b, 0);

  const filteredGrants = grants.filter((g) => {
    const matchesSearch =
      g.programme_key.toLowerCase().includes(search.toLowerCase()) ||
      g.call_code.toLowerCase().includes(search.toLowerCase()) ||
      (g.project_title && g.project_title.toLowerCase().includes(search.toLowerCase())) ||
      (g.uat_name && g.uat_name.toLowerCase().includes(search.toLowerCase()));
    const matchesStatus = !statusFilter || g.status === statusFilter;
    return matchesSearch && matchesStatus;
  });
  const filteredOpportunities = opportunities.filter((call) => {
    const haystack = [call.title, call.programme, call.action_type, call.status].filter(Boolean).join(' ').toLowerCase();
    return haystack.includes(opportunitySearch.toLowerCase()) &&
      (!opportunityProgrammeFilter || call.programme === opportunityProgrammeFilter);
  });
  const opportunityProgrammes = [...new Set(opportunities.map((call) => call.programme).filter(Boolean))].sort();
  const checkedLabel = opportunitiesCheckedAt
    ? new Date(opportunitiesCheckedAt).toLocaleString('ro-RO')
    : 'încă neverificat';

  return (
    <div className="flex flex-col h-full bg-slate-950 text-slate-100 overflow-hidden">
      {/* Top Header */}
      <div className="p-4 bg-slate-900/90 border-b border-slate-800 backdrop-blur shrink-0 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 flex items-center justify-center shadow-lg shadow-purple-900/30">
              <Euro className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                EWB-RO Funding & Grants Command Hub
                <span className="text-xs px-2 py-0.5 rounded-full bg-purple-900/60 border border-purple-700/60 text-purple-300 font-mono">
                  MySMIS 2021+ & CSR
                </span>
              </h1>
              <p className="text-xs text-slate-400">
                Monitorizare apeluri nerambursabile, co-finanțări CSR, scoring ETF și devize HG 907/2016
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={fetchFundingData}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
              title="Reîmprospătează"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={() => {
                setEditingGrant(null);
                setGrantForm({
                  project_id: projects[0]?.project_id || '',
                  programme_key: 'PoIDS',
                  call_code: '',
                  managing_authority: 'MIPE — AM PoIDS',
                  status: 'DRAFTING',
                  grant_amount_eur: 45000,
                  uat_cofinancing_eur: 1000,
                  csr_matching_eur: 10000,
                  etf_score: 90.0,
                  submission_deadline: '',
                  mysmis_code: '',
                });
                setShowGrantModal(true);
              }}
              className="px-3 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-white font-medium text-xs flex items-center gap-1.5 shadow-lg shadow-purple-600/20 transition-all"
            >
              <Plus className="w-4 h-4" />
              Cerere Nouă de Grant
            </button>
          </div>
        </div>

        {/* Global Financial Metrics Bar */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Granturi Solicitate</span>
            <span className="text-sm font-bold text-purple-400 font-mono">
              €{(stats?.total_grant_requested_eur || 0).toLocaleString('ro-RO')}
            </span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Matching CSR Donat</span>
            <span className="text-sm font-bold text-emerald-400 font-mono">
              €{(stats?.total_csr_matching_eur || 0).toLocaleString('ro-RO')}
            </span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Fonduri Contractate</span>
            <span className="text-sm font-bold text-amber-400 font-mono">
              €{(stats?.total_contracted_eur || 0).toLocaleString('ro-RO')}
            </span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Scor Mediu ETF</span>
            <span className="text-sm font-bold text-blue-400 font-mono">
              {stats?.avg_etf_score || 88.5} / 100 pct
            </span>
          </div>
        </div>

        {/* Navigation Workspace Sub-Tabs */}
        <div className="flex border-b border-slate-800 pt-1 gap-2">
          <button
            onClick={() => setActiveTab('grants')}
            className={`px-3 py-2 text-xs font-semibold flex items-center gap-1.5 border-b-2 transition-all ${
              activeTab === 'grants'
                ? 'border-purple-500 text-purple-400'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <FileCheck2 className="w-4 h-4" />
            Cereri de Finanțare Active ({grants.length})
          </button>
          <button
            onClick={() => setActiveTab('opportunities')}
            className={`px-3 py-2 text-xs font-semibold flex items-center gap-1.5 border-b-2 transition-all ${
              activeTab === 'opportunities'
                ? 'border-purple-500 text-purple-400'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Search className="w-4 h-4" />
            Apeluri oficiale ({opportunities.length})
          </button>
          <button
            onClick={() => setActiveTab('simulator')}
            className={`px-3 py-2 text-xs font-semibold flex items-center gap-1.5 border-b-2 transition-all ${
              activeTab === 'simulator'
                ? 'border-purple-500 text-purple-400'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Calculator className="w-4 h-4" />
            Simulator Punctaj ETF (0–100)
          </button>
          <button
            onClick={() => setActiveTab('deviz')}
            className={`px-3 py-2 text-xs font-semibold flex items-center gap-1.5 border-b-2 transition-all ${
              activeTab === 'deviz'
                ? 'border-purple-500 text-purple-400'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <FileSpreadsheet className="w-4 h-4" />
            Deviz General HG 907/2016
          </button>
        </div>
      </div>

      {/* Main Tab Content */}
      <div className="flex-1 overflow-y-auto p-4">
        {activeTab === 'opportunities' && (
          <section className="mx-auto max-w-6xl space-y-4" aria-label="Official funding opportunity scanner">
            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-white">Apeluri de finanțare active — scanare oficială</h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Sursă: <a className="text-sky-400 underline" href="https://oportunitati-ue.gov.ro/apeluri/?_sfm_status=activ" target="_blank" rel="noreferrer">MIPE — oportunitati-ue.gov.ro</a>
                    {' · '}Verificat: {checkedLabel}
                    {opportunitiesCacheState === 'fresh' && <span className="ml-2 text-emerald-400">date curente din cache</span>}
                    {opportunitiesCacheState === 'stale' && <span className="ml-2 font-semibold text-amber-300">date vechi — ultima reîmprospătare a eșuat</span>}
                    {opportunitiesCacheState === 'offline' && <span className="ml-2 font-semibold text-rose-300">offline — nu există date curente confirmate</span>}
                  </p>
                  {opportunitiesError && (
                    <p role="alert" className="mt-2 text-xs text-amber-300">{opportunitiesError}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => fetchOpportunities(true)}
                  disabled={opportunitiesLoading}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 disabled:opacity-60"
                >
                  <RefreshCw className={`h-4 w-4 ${opportunitiesLoading ? 'animate-spin' : ''}`} />
                  Reîmprospătează din sursa oficială
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                <div className="relative min-w-[220px] flex-1">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    aria-label="Caută apeluri oficiale"
                    value={opportunitySearch}
                    onChange={(event) => setOpportunitySearch(event.target.value)}
                    placeholder="Caută titlu, program sau tip de acțiune..."
                    className="w-full rounded-lg border border-slate-800 bg-slate-950 py-2 pl-9 pr-3 text-xs text-slate-200 placeholder:text-slate-500"
                  />
                </div>
                <select
                  aria-label="Filtrează după program"
                  value={opportunityProgrammeFilter}
                  onChange={(event) => setOpportunityProgrammeFilter(event.target.value)}
                  className="min-w-[190px] rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200"
                >
                  <option value="">Toate programele</option>
                  {opportunityProgrammes.map((programme) => <option key={programme} value={programme}>{programme}</option>)}
                </select>
              </div>
              <label className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
                <span>SIRUTA pentru draftul de finanțare:</span>
                <input
                  aria-label="SIRUTA pentru draft"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  value={sirutaForDraft}
                  onChange={(event) => setSirutaForDraft(event.target.value.replace(/\D/g, '').slice(0, 6))}
                  placeholder="ex. 240009"
                  className="w-32 rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
                />
                <span className="text-[11px] text-slate-500">Draftul necesită un UAT evaluat; verifică ulterior ghidul și eligibilitatea apelului.</span>
              </label>
            </div>

            {opportunityDraft && (
              <div className="space-y-2 rounded-xl border border-emerald-800/70 bg-emerald-950/30 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-emerald-200">Draft de planificare generat — {opportunityDraft.programme}</h3>
                    <p className="text-xs text-slate-300">{opportunityDraft.title}</p>
                  </div>
                  <button type="button" onClick={() => setOpportunityDraft(null)} aria-label="Închide draftul" className="rounded p-1 text-slate-300 hover:bg-slate-800"><X className="h-4 w-4" /></button>
                </div>
                <p className="text-xs text-amber-200">Document de lucru, nu propunere verificată sau confirmare de eligibilitate. Datele scannerului nu înlocuiesc ghidul solicitantului, apelul oficial sau validarea tehnică și financiară.</p>
                <details className="rounded-lg bg-slate-950/80 p-3">
                  <summary className="cursor-pointer text-xs font-semibold text-sky-300">Vezi dosarul MySMIS de lucru</summary>
                  <pre className="mt-3 max-h-[32rem] overflow-auto whitespace-pre-wrap text-[11px] leading-relaxed text-slate-300">{opportunityDraft.data.mysmis_markdown_export}</pre>
                </details>
              </div>
            )}
            {opportunityDraftError && (
              <p role="alert" className="rounded-lg border border-rose-900/60 bg-rose-950/30 p-3 text-xs text-rose-200">{opportunityDraftError}</p>
            )}

            {opportunitiesLoading && opportunities.length === 0 && (
              <p role="status" className="rounded-xl border border-slate-800 bg-slate-900 p-6 text-center text-sm text-slate-300">Se încarcă apelurile active din portalul MIPE…</p>
            )}
            {!opportunitiesLoading && opportunitiesCacheState === 'offline' && opportunities.length === 0 && (
              <div role="status" className="rounded-xl border border-rose-900/60 bg-rose-950/30 p-6 text-center text-sm text-rose-200">
                Lista oficială nu este disponibilă momentan. Reîncearcă scanarea; nu sunt afișate rezultate presupuse.
              </div>
            )}
            {opportunities.length > 0 && filteredOpportunities.length === 0 && (
              <p className="rounded-xl border border-slate-800 bg-slate-900 p-6 text-center text-sm text-slate-400">Nu există apeluri care să corespundă filtrelor.</p>
            )}
            {filteredOpportunities.length > 0 && (
              <div className="grid gap-3 md:grid-cols-2">
                {filteredOpportunities.map((call) => (
                  <article key={call.official_url} className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/80 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="text-sm font-semibold leading-snug text-white">{call.title}</h3>
                      <span className="shrink-0 rounded-full border border-emerald-800 bg-emerald-950/60 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">{call.status || 'Activ'}</span>
                    </div>
                    <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                      <div><dt className="text-slate-500">Program</dt><dd className="mt-0.5 text-slate-200">{call.programme || 'Nespecificat în listă'}</dd></div>
                      <div><dt className="text-slate-500">Tip acțiune</dt><dd className="mt-0.5 text-slate-200">{call.action_type || 'Nespecificat'}</dd></div>
                      <div><dt className="text-slate-500">Deschidere</dt><dd className="mt-0.5 text-slate-200">{call.opening_date || '—'}</dd></div>
                      <div><dt className="text-slate-500">Termen limită</dt><dd className="mt-0.5 text-slate-200">{call.deadline || 'Consultați apelul oficial'}</dd></div>
                    </dl>
                    <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
                      <a href={call.official_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-400 hover:text-sky-300">
                        Deschide apelul oficial <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                      {call.supported_programme_key ? (
                        <button
                          type="button"
                          onClick={() => generateOpportunityDraft(call)}
                          disabled={!/^\d{1,6}$/.test(sirutaForDraft) || Boolean(generatingOpportunity)}
                          className="rounded-lg bg-purple-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-purple-600 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          {generatingOpportunity === call.official_url ? 'Se generează…' : 'Generează draft dosar'}
                        </button>
                      ) : (
                        <span className="text-[11px] text-slate-500">Program fără șablon de dosar sigur</span>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {/* TAB 1: GRANTS TABLE */}
        {activeTab === 'grants' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
                <input
                  type="text"
                  placeholder="Caută după apel, proiect sau UAT..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder-slate-500 focus:outline-none focus:border-purple-500"
                />
              </div>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-2.5 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
              >
                <option value="">Toate Statusurile</option>
                <option value="DRAFTING">În Redactare (Draft)</option>
                <option value="SUBMITTED">Depus în MySMIS</option>
                <option value="CONTRACTED">Contractat & Finanțat</option>
                <option value="REJECTED">Respins</option>
              </select>
            </div>

            <div className="bg-slate-900/80 border border-slate-800 rounded-xl overflow-hidden shadow-lg">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-950 text-slate-400 text-[11px] uppercase tracking-wider border-b border-slate-800">
                    <tr>
                      <th className="p-3">Cod Grant / MySMIS</th>
                      <th className="p-3">Program & Apel</th>
                      <th className="p-3">Proiect Asociat & UAT</th>
                      <th className="p-3 text-right">Sumă Grant (€)</th>
                      <th className="p-3 text-right">CSR Matching (€)</th>
                      <th className="p-3 text-center">Scor ETF</th>
                      <th className="p-3 text-center">Status</th>
                      <th className="p-3 text-center">Acțiuni</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80 font-mono">
                    {filteredGrants.map((g) => (
                      <tr key={g.grant_id} className="hover:bg-slate-800/40 transition-colors">
                        <td className="p-3">
                          <div className="font-bold text-purple-400">{g.grant_id}</div>
                          {g.mysmis_code && (
                            <span className="text-[10px] text-slate-400 block">{g.mysmis_code}</span>
                          )}
                        </td>
                        <td className="p-3 font-sans">
                          <div className="font-semibold text-white">{g.programme_key}</div>
                          <div className="text-[10px] text-slate-400">{g.call_code}</div>
                        </td>
                        <td className="p-3 font-sans">
                          <div className="font-medium text-slate-200">{g.project_title || g.project_id}</div>
                          <div className="text-[10px] text-slate-400">{g.uat_name}, {g.county}</div>
                        </td>
                        <td className="p-3 text-right font-bold text-amber-400">
                          €{g.grant_amount_eur.toLocaleString('ro-RO')}
                        </td>
                        <td className="p-3 text-right text-emerald-400">
                          €{g.csr_matching_eur.toLocaleString('ro-RO')}
                        </td>
                        <td className="p-3 text-center">
                          <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                            g.etf_score >= 85 ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/50' : 'bg-amber-950 text-amber-400 border border-amber-800/50'
                          }`}>
                            {g.etf_score} pct
                          </span>
                        </td>
                        <td className="p-3 text-center font-sans">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            g.status === 'CONTRACTED' ? 'bg-emerald-900/60 text-emerald-300 border border-emerald-700/60' :
                            g.status === 'SUBMITTED' ? 'bg-blue-900/60 text-blue-300 border border-blue-700/60' :
                            g.status === 'REJECTED' ? 'bg-rose-900/60 text-rose-300 border border-rose-700/60' :
                            'bg-slate-800 text-slate-300 border border-slate-700'
                          }`}>
                            {g.status}
                          </span>
                        </td>
                        <td className="p-3 text-center font-sans">
                          <div className="flex items-center justify-center gap-1.5">
                            <button
                              onClick={() => {
                                setEditingGrant(g);
                                setGrantForm({
                                  project_id: g.project_id,
                                  programme_key: g.programme_key,
                                  call_code: g.call_code,
                                  managing_authority: g.managing_authority,
                                  status: g.status,
                                  grant_amount_eur: g.grant_amount_eur,
                                  uat_cofinancing_eur: g.uat_cofinancing_eur,
                                  csr_matching_eur: g.csr_matching_eur,
                                  etf_score: g.etf_score,
                                  submission_deadline: g.submission_deadline || '',
                                  mysmis_code: g.mysmis_code || '',
                                });
                                setShowGrantModal(true);
                              }}
                              className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
                              title="Editează"
                            >
                              <Edit2 className="w-3.5 h-3.5" />
                            </button>
                            <button
                              onClick={() => handleDeleteGrant(g.grant_id)}
                              className="p-1 rounded bg-rose-950/40 hover:bg-rose-900/60 text-rose-400 border border-rose-800/40 transition-colors"
                              title="Șterge"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: INTERACTIVE ETF SCORING SIMULATOR */}
        {activeTab === 'simulator' && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div>
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <Calculator className="w-5 h-5 text-purple-400" />
                    Simulator Evaluare Tehnico-Financiară (ETF 0–100 puncte)
                  </h2>
                  <p className="text-xs text-slate-400">
                    Calcul determinist al șanselor de finanțare conform grilelor MySMIS 2021-2027 pentru infrastructură socială
                  </p>
                </div>
                <div className="text-right">
                  <div className={`text-2xl font-black font-mono ${
                    totalEtfScore >= 85 ? 'text-emerald-400' : totalEtfScore >= 70 ? 'text-amber-400' : 'text-rose-400'
                  }`}>
                    {totalEtfScore} / 100 pct
                  </div>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                    totalEtfScore >= 85 ? 'bg-emerald-950 text-emerald-300 border border-emerald-800' :
                    totalEtfScore >= 70 ? 'bg-amber-950 text-amber-300 border border-amber-800' :
                    'bg-rose-950 text-rose-300 border border-rose-800'
                  }`}>
                    {totalEtfScore >= 85 ? '🏆 Eligible Prioritar Finanțare' : totalEtfScore >= 70 ? '⚠️ Necesită Îmbunătățiri' : '❌ Risc Respingere'}
                  </span>
                </div>
              </div>

              {/* Sliders for the 5 official criteria */}
              <div className="space-y-4 pt-2">
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-200">1. Gradul de Vulnerabilitate Comunitară RVI (Max 30 pct)</span>
                    <span className="font-mono text-purple-400 font-bold">{etfCriteria.vulnerability} pct</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="30"
                    value={etfCriteria.vulnerability}
                    onChange={(e) => setEtfCriteria({ ...etfCriteria, vulnerability: parseInt(e.target.value, 10) })}
                    className="w-full accent-purple-500 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-slate-400">Scor RVI &gt; 75 acordă 30 pct; RVI 50–74.9 acordă 20 pct; RVI &lt; 50 acordă 10 pct.</p>
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-200">2. Calitatea Soluției & Conformitatea Tehnică (Max 25 pct)</span>
                    <span className="font-mono text-purple-400 font-bold">{etfCriteria.engineeringSolution} pct</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="25"
                    value={etfCriteria.engineeringSolution}
                    onChange={(e) => setEtfCriteria({ ...etfCriteria, engineeringSolution: parseInt(e.target.value, 10) })}
                    className="w-full accent-purple-500 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-slate-400">Respectare SR EN 62124 (solar), NTPA-001/011 (fitodepurare) și ISO 6346 (EduPod).</p>
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-200">3. Maturitatea Parteneriatului & Dreptul de Uz (Max 20 pct)</span>
                    <span className="font-mono text-purple-400 font-bold">{etfCriteria.partnershipReadiness} pct</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="20"
                    value={etfCriteria.partnershipReadiness}
                    onChange={(e) => setEtfCriteria({ ...etfCriteria, partnershipReadiness: parseInt(e.target.value, 10) })}
                    className="w-full accent-purple-500 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-slate-400">Acord de parteneriat încheiat cu UAT + extras CF teren sau aviz de principiu Consiliu Local.</p>
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-200">4. Contribuția DNSH & Tranziție Ecologică (Max 15 pct)</span>
                    <span className="font-mono text-purple-400 font-bold">{etfCriteria.dnshGreen} pct</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="15"
                    value={etfCriteria.dnshGreen}
                    onChange={(e) => setEtfCriteria({ ...etfCriteria, dnshGreen: parseInt(e.target.value, 10) })}
                    className="w-full accent-purple-500 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-slate-400">Conformitate strictă cu principiul "Do No Significant Harm" și reciclare materiale la scoaterea din uz.</p>
                </div>

                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-200">5. Eficiență Bugetară & Co-Finanțare CSR (Max 10 pct)</span>
                    <span className="font-mono text-purple-400 font-bold">{etfCriteria.budgetEfficiency} pct</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="10"
                    value={etfCriteria.budgetEfficiency}
                    onChange={(e) => setEtfCriteria({ ...etfCriteria, budgetEfficiency: parseInt(e.target.value, 10) })}
                    className="w-full accent-purple-500 h-1.5 bg-slate-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-slate-400">Aportul echipamentelor CSR din donații crește punctajul datorită scăderii grantului net cerut.</p>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: DEVIZ GENERAL HG 907/2016 */}
        {activeTab === 'deviz' && (
          <div className="max-w-4xl mx-auto space-y-4">
            <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div>
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <FileSpreadsheet className="w-5 h-5 text-emerald-400" />
                    Structură Deviz General — Conform H.G. nr. 907/2016
                  </h2>
                  <p className="text-xs text-slate-400">
                    Defalcarea obligatorie a costurilor eligibile pe capitolele 1–6 pentru cererile de finanțare nerambursabilă
                  </p>
                </div>
              </div>

              <div className="space-y-3 font-mono text-xs">
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center">
                  <div>
                    <span className="text-slate-400 block font-sans font-semibold">Capitolul 1 — Cheltuieli pentru obținerea și amenajarea terenului</span>
                    <span className="text-[11px] text-slate-500">Studiu geotehnic, ridicare topo stereo 70, amenajare amplasament</span>
                  </div>
                  <span className="text-slate-300 font-bold">€1,500.00</span>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center">
                  <div>
                    <span className="text-slate-400 block font-sans font-semibold">Capitolul 2 — Cheltuieli pentru asigurarea utilităților</span>
                    <span className="text-[11px] text-slate-500">Racord provizoriu șantier / foraj de mică adâncime apă potabilă</span>
                  </div>
                  <span className="text-slate-300 font-bold">€1,200.00</span>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center">
                  <div>
                    <span className="text-slate-400 block font-sans font-semibold">Capitolul 3 — Cheltuieli pentru proiectare și asistență tehnică</span>
                    <span className="text-[11px] text-slate-500">Proiect tehnic D.T.A.C., verificator atestat proiecte MLPAT, asistență tehnică dirigenție de șantier</span>
                  </div>
                  <span className="text-slate-300 font-bold">€4,800.00</span>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center border-l-4 border-l-amber-500">
                  <div>
                    <span className="text-amber-400 block font-sans font-semibold">Capitolul 4 — Cheltuieli pentru investiția de bază (BOM)</span>
                    <span className="text-[11px] text-slate-400">Panouri solare, stocare LiFePO4, membrană EPDM, substrat pietriș, decantor Imhoff, container EduPod</span>
                  </div>
                  <span className="text-amber-400 font-bold text-sm">€34,200.00</span>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center">
                  <div>
                    <span className="text-slate-400 block font-sans font-semibold">Capitolul 5 — Alte cheltuieli</span>
                    <span className="text-[11px] text-slate-500">Organizare de șantier, cote I.S.C. (0.5% + 0.1%), cheltuieli diverse și neprevăzute (5%)</span>
                  </div>
                  <span className="text-slate-300 font-bold">€2,850.00</span>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 flex justify-between items-center">
                  <div>
                    <span className="text-slate-400 block font-sans font-semibold">Capitolul 6 — Cheltuieli pentru probe tehnologice și teste</span>
                    <span className="text-[11px] text-slate-500">Măsurători PRAM buletin de verificare rezistență dispersie priză de pământ, analize ape efluent NTPA-001</span>
                  </div>
                  <span className="text-slate-300 font-bold">€850.00</span>
                </div>

                <div className="pt-2 border-t border-slate-800 flex justify-between items-center font-bold text-sm bg-purple-950/20 p-3 rounded-lg border border-purple-900/30">
                  <span className="text-white font-sans">VALOARE TOTALĂ DEVIZ GENERAL (FĂRĂ TVA):</span>
                  <span className="text-purple-400">€45,400.00</span>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Grant Creation / Edit Modal */}
      {showGrantModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-lg flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <Euro className="w-4 h-4 text-purple-400" />
                {editingGrant ? 'Editare Cerere Grant' : 'Înregistrare Cerere Nouă Grant'}
              </h2>
              <button
                onClick={() => setShowGrantModal(false)}
                className="p-1 rounded text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveGrant} className="p-4 overflow-y-auto space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Proiect EWB-RO Asociat *</label>
                <select
                  required
                  value={grantForm.project_id}
                  onChange={(e) => setGrantForm({ ...grantForm, project_id: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                >
                  <option value="">Selectează un proiect din pipeline</option>
                  {projects.map((p) => (
                    <option key={p.project_id} value={p.project_id}>
                      {p.title} ({p.uat_name}, {p.county})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Program Finanțare</label>
                  <p className="mb-1 text-[10px] text-slate-500">Șablon de program, nu confirmare de apel activ. Introdu codul și termenul din anunțul oficial verificat.</p>
                  <select
                    value={grantForm.programme_key}
                    onChange={(e) => setGrantForm({ ...grantForm, programme_key: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  >
                    {PROGRAMMES.map((prog) => (
                      <option key={prog.key} value={prog.key}>{prog.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Status Cerere</label>
                  <select
                    value={grantForm.status}
                    onChange={(e) => setGrantForm({ ...grantForm, status: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  >
                    <option value="DRAFTING">În Redactare (Draft)</option>
                    <option value="SUBMITTED">Depus în MySMIS</option>
                    <option value="CONTRACTED">Contractat & Finanțat</option>
                    <option value="REJECTED">Respins</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Cod Apel / MySMIS</label>
                  <input
                    type="text"
                    required
                    value={grantForm.call_code}
                    onChange={(e) => setGrantForm({ ...grantForm, call_code: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Cod Înregistrare MySMIS</label>
                  <input
                    type="text"
                    placeholder="SMIS-319201"
                    value={grantForm.mysmis_code}
                    onChange={(e) => setGrantForm({ ...grantForm, mysmis_code: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Grant Cerut (€) *</label>
                  <input
                    type="number"
                    required
                    value={grantForm.grant_amount_eur}
                    onChange={(e) => setGrantForm({ ...grantForm, grant_amount_eur: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Co-Finanțare CSR (€)</label>
                  <input
                    type="number"
                    value={grantForm.csr_matching_eur}
                    onChange={(e) => setGrantForm({ ...grantForm, csr_matching_eur: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Scor ETF Estimat</label>
                  <input
                    type="number"
                    step="0.5"
                    value={grantForm.etf_score}
                    onChange={(e) => setGrantForm({ ...grantForm, etf_score: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowGrantModal(false)}
                  className="px-3 py-1.5 text-xs text-slate-400 hover:text-white"
                >
                  Anulează
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 bg-purple-600 hover:bg-purple-500 text-white rounded-lg text-xs font-medium shadow-lg shadow-purple-600/30"
                >
                  Salvează Cererea
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
