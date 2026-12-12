import React, { useState, useEffect } from 'react';
import {
  FolderGit2,
  Plus,
  Search,
  Filter,
  ArrowRight,
  ArrowLeft,
  Euro,
  MapPin,
  User,
  Phone,
  Layers,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Zap,
  Droplets,
  GraduationCap,
  Building,
  Trash2,
  Edit3,
  X,
  RefreshCw,
  ExternalLink
} from 'lucide-react';

const STAGES = [
  { key: 'TRIAGE', label: 'Triage & Deficite', color: 'border-slate-600 bg-slate-800/40 text-slate-300' },
  { key: 'FIELD_SURVEY', label: 'Audit Teren PWA', color: 'border-blue-600 bg-blue-950/30 text-blue-300' },
  { key: 'ENGINEERING_BOM', label: 'Dimensionare BOM', color: 'border-amber-600 bg-amber-950/30 text-amber-300' },
  { key: 'FUNDING_CSR', label: 'Finanțare & CSR', color: 'border-purple-600 bg-purple-950/30 text-purple-300' },
  { key: 'EXECUTION', label: 'Execuție Șantier', color: 'border-orange-600 bg-orange-950/30 text-orange-300' },
  { key: 'OPERATIONS_IOT', label: 'Operare & IoT', color: 'border-emerald-600 bg-emerald-950/30 text-emerald-300' },
];

const INTERVENTION_CONFIG = {
  OFFGRID_PV: { label: 'Solar Off-Grid', icon: Zap, badge: 'bg-amber-900/40 text-amber-400 border-amber-700/50' },
  SANITATION: { label: 'Fitodepurare HSSF', icon: Droplets, badge: 'bg-cyan-900/40 text-cyan-400 border-cyan-700/50' },
  EDUCATION: { label: 'EduPod Modular', icon: GraduationCap, badge: 'bg-emerald-900/40 text-emerald-400 border-emerald-700/50' },
  INTEGRATED: { label: 'Integrat EWB', icon: Building, badge: 'bg-purple-900/40 text-purple-400 border-purple-700/50' },
};

export default function ProjectsPipelineView({ apiBaseUrl = '', onNavigateToRadar }) {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [stageFilter, setStageFilter] = useState('');
  const [countyFilter, setCountyFilter] = useState('');
  const [interventionFilter, setInterventionFilter] = useState('');
  
  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedProject, setSelectedProject] = useState(null);
  const [actionLoading, setActionLoading] = useState(false);

  // Form state for creating a new project
  const [newProjectForm, setNewProjectForm] = useState({
    title: '',
    siruta: '',
    uat_name: '',
    county: '',
    stage: 'TRIAGE',
    intervention_type: 'OFFGRID_PV',
    priority_tier: 'HIGH',
    project_lead: 'Ing. Andrei Munteanu (ANRE IIB)',
    lead_phone: '+40 742 110 201',
    partner_entity: '',
    target_households: 15,
    target_pe: 0,
    target_students: 0,
    estimated_capex_eur: 30000,
    csr_funded_eur: 0,
    grant_requested_eur: 30000,
    notes: '',
  });

  const fetchProjects = async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (stageFilter) params.append('stage', stageFilter);
      if (countyFilter) params.append('county', countyFilter);
      if (interventionFilter) params.append('intervention_type', interventionFilter);
      if (search) params.append('search', search);

      const res = await fetch(`${apiBaseUrl}/api/v1/projects?${params.toString()}`);
      if (res.ok) {
        const data = await res.json();
        setProjects(data);
      }
    } catch (err) {
      console.error('Failed to fetch projects pipeline:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProjects();
  }, [stageFilter, countyFilter, interventionFilter, search]);

  const handleStageChange = async (projectId, newStage) => {
    try {
      setActionLoading(true);
      const res = await fetch(`${apiBaseUrl}/api/v1/projects/${projectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ stage: newStage }),
      });
      if (res.ok) {
        await fetchProjects();
        if (selectedProject && selectedProject.project_id === projectId) {
          setSelectedProject((prev) => ({ ...prev, stage: newStage }));
        }
      }
    } catch (err) {
      console.error('Failed to change stage:', err);
    } finally {
      setActionLoading(false);
    }
  };

  const handleDeleteProject = async (projectId) => {
    if (!window.confirm(`Confirmi ștergerea proiectului ${projectId}?`)) return;
    try {
      setActionLoading(true);
      const res = await fetch(`${apiBaseUrl}/api/v1/projects/${projectId}`, { method: 'DELETE' });
      if (res.ok) {
        setSelectedProject(null);
        await fetchProjects();
      }
    } catch (err) {
      console.error('Failed to delete project:', err);
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    try {
      setActionLoading(true);
      const payload = {
        ...newProjectForm,
        siruta: parseInt(newProjectForm.siruta, 10),
        target_households: parseInt(newProjectForm.target_households, 10) || 0,
        target_pe: parseInt(newProjectForm.target_pe, 10) || 0,
        target_students: parseInt(newProjectForm.target_students, 10) || 0,
        estimated_capex_eur: parseFloat(newProjectForm.estimated_capex_eur) || 0,
        csr_funded_eur: parseFloat(newProjectForm.csr_funded_eur) || 0,
        grant_requested_eur: parseFloat(newProjectForm.grant_requested_eur) || 0,
      };

      const res = await fetch(`${apiBaseUrl}/api/v1/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (res.ok) {
        setShowCreateModal(false);
        await fetchProjects();
      }
    } catch (err) {
      console.error('Failed to create project:', err);
    } finally {
      setActionLoading(false);
    }
  };

  // Aggregated KPIs
  const totalCapex = projects.reduce((acc, p) => acc + (p.estimated_capex_eur || 0), 0);
  const totalCsr = projects.reduce((acc, p) => acc + (p.csr_funded_eur || 0), 0);
  const totalGrant = projects.reduce((acc, p) => acc + (p.grant_requested_eur || 0), 0);

  const countiesList = Array.from(new Set(projects.map((p) => p.county))).filter(Boolean);

  return (
    <div className="flex flex-col h-full bg-slate-950 text-slate-100 overflow-hidden">
      {/* Top Header & Operational KPIs */}
      <div className="p-4 bg-slate-900/90 border-b border-slate-800 backdrop-blur shrink-0 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center shadow-lg shadow-blue-900/30">
              <FolderGit2 className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                EWB-RO Operations Pipeline
                <span className="text-xs px-2 py-0.5 rounded-full bg-blue-900/60 border border-blue-700/60 text-blue-300 font-mono">
                  6-Stage Lifecycle
                </span>
              </h1>
              <p className="text-xs text-slate-400">
                Gestiunea operativă a intervențiilor umanitare inginerești de la deficitul GIS până la execuție și telemetrie
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={fetchProjects}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
              title="Reîmprospătează"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={() => setShowCreateModal(true)}
              className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center gap-1.5 shadow-lg shadow-blue-600/20 transition-all"
            >
              <Plus className="w-4 h-4" />
              Proiect Nou
            </button>
          </div>
        </div>

        {/* Global Financial & Activity Badges */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Proiecte Active</span>
            <span className="text-sm font-bold text-white font-mono">{projects.length} inițiative</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Buget Total (CAPEX)</span>
            <span className="text-sm font-bold text-amber-400 font-mono">€{totalCapex.toLocaleString('ro-RO')}</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Echipamente CSR</span>
            <span className="text-sm font-bold text-emerald-400 font-mono">€{totalCsr.toLocaleString('ro-RO')}</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Finanțări Solicitate</span>
            <span className="text-sm font-bold text-purple-400 font-mono">€{totalGrant.toLocaleString('ro-RO')}</span>
          </div>
        </div>

        {/* Filter Toolbar */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="Caută după titlu, UAT sau primărie..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <select
            value={stageFilter}
            onChange={(e) => setStageFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="">Toate Etapele</option>
            {STAGES.map((s) => (
              <option key={s.key} value={s.key}>{s.label}</option>
            ))}
          </select>

          <select
            value={interventionFilter}
            onChange={(e) => setInterventionFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="">Toate Domeniile</option>
            <option value="OFFGRID_PV">Solar Off-Grid</option>
            <option value="SANITATION">Fitodepurare HSSF</option>
            <option value="EDUCATION">EduPod Modular</option>
            <option value="INTEGRATED">Integrat EWB</option>
          </select>

          {countiesList.length > 0 && (
            <select
              value={countyFilter}
              onChange={(e) => setCountyFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
            >
              <option value="">Toate Județele</option>
              {countiesList.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* Main Kanban Board Across 6 Lifecycle Stages */}
      <div className="flex-1 overflow-x-auto overflow-y-hidden p-4">
        <div className="flex gap-4 h-full min-w-max pb-2">
          {STAGES.map((stage, idx) => {
            const stageProjects = projects.filter((p) => p.stage === stage.key);
            const stageCapex = stageProjects.reduce((acc, p) => acc + (p.estimated_capex_eur || 0), 0);

            return (
              <div
                key={stage.key}
                className="w-80 flex flex-col bg-slate-900/60 rounded-xl border border-slate-800/80 shadow-md overflow-hidden"
              >
                {/* Stage Header */}
                <div className={`p-3 border-b border-slate-800 bg-slate-900/90 flex items-center justify-between`}>
                  <div className="flex items-center space-x-2">
                    <span className="w-5 h-5 rounded-full bg-slate-800 border border-slate-700 text-slate-300 text-[10px] font-bold flex items-center justify-center">
                      {idx + 1}
                    </span>
                    <span className="font-semibold text-xs text-slate-200">{stage.label}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-800 border border-slate-700/80 font-mono text-slate-300">
                      {stageProjects.length}
                    </span>
                  </div>
                </div>

                <div className="px-3 py-1 bg-slate-950/40 border-b border-slate-800/40 text-[10px] text-slate-400 flex justify-between font-mono">
                  <span>Volum Etapă:</span>
                  <span className="text-amber-400 font-semibold">€{stageCapex.toLocaleString('ro-RO')}</span>
                </div>

                {/* Cards Container */}
                <div className="flex-1 overflow-y-auto p-2.5 space-y-2.5">
                  {stageProjects.map((p) => {
                    const intConfig = INTERVENTION_CONFIG[p.intervention_type] || INTERVENTION_CONFIG.INTEGRATED;
                    const IconComp = intConfig.icon;

                    return (
                      <div
                        key={p.project_id}
                        className="bg-slate-950 border border-slate-800/90 rounded-lg p-3 hover:border-slate-700 transition-all shadow-sm hover:shadow-md cursor-pointer flex flex-col justify-between"
                        onClick={() => setSelectedProject(p)}
                      >
                        <div className="space-y-2">
                          <div className="flex items-center justify-between">
                            <span className={`text-[10px] px-2 py-0.5 rounded border font-medium flex items-center gap-1 ${intConfig.badge}`}>
                              <IconComp className="w-3 h-3" />
                              {intConfig.label}
                            </span>
                            <span className={`text-[10px] px-1.5 py-0.2 rounded font-mono font-bold ${
                              p.priority_tier === 'CRITICAL' ? 'text-rose-400 bg-rose-950/40 border border-rose-800/50' :
                              p.priority_tier === 'HIGH' ? 'text-amber-400 bg-amber-950/40 border border-amber-800/50' :
                              'text-blue-400 bg-blue-950/40 border border-blue-800/50'
                            }`}>
                              {p.priority_tier}
                            </span>
                          </div>

                          <h3 className="text-xs font-semibold text-slate-100 line-clamp-2 hover:text-blue-400 transition-colors">
                            {p.title}
                          </h3>

                          <div className="flex items-center text-[11px] text-slate-400 gap-1">
                            <MapPin className="w-3 h-3 text-slate-500 shrink-0" />
                            <span className="truncate">{p.uat_name}, {p.county} (SIRUTA {p.siruta})</span>
                          </div>

                          <div className="flex items-center text-[10px] text-slate-400 gap-1">
                            <User className="w-3 h-3 text-slate-500 shrink-0" />
                            <span className="truncate">{p.project_lead}</span>
                          </div>
                        </div>

                        {/* Financial and Beneficiaries Snippet */}
                        <div className="mt-3 pt-2 border-t border-slate-800/80 space-y-1.5">
                          <div className="flex items-center justify-between text-[11px] font-mono">
                            <span className="text-slate-400">CAPEX Estimat:</span>
                            <span className="font-bold text-amber-400">€{(p.estimated_capex_eur || 0).toLocaleString('ro-RO')}</span>
                          </div>

                          <div className="flex items-center justify-between text-[10px] text-slate-400">
                            <span>Beneficiari:</span>
                            <span className="font-mono text-slate-300">
                              {p.target_households > 0 && `${p.target_households} gosp.`}
                              {p.target_pe > 0 && `${p.target_pe} LE`}
                              {p.target_students > 0 && `${p.target_students} elevi`}
                            </span>
                          </div>

                          {/* Quick Stage Transitions */}
                          <div className="flex items-center justify-between pt-1 gap-1" onClick={(e) => e.stopPropagation()}>
                            {idx > 0 ? (
                              <button
                                onClick={() => handleStageChange(p.project_id, STAGES[idx - 1].key)}
                                className="px-2 py-1 text-[10px] rounded bg-slate-900 hover:bg-slate-800 text-slate-300 border border-slate-800 flex items-center gap-1 transition-colors"
                                title={`Mută în ${STAGES[idx - 1].label}`}
                              >
                                <ArrowLeft className="w-2.5 h-2.5" />
                                Înapoi
                              </button>
                            ) : <div />}

                            {idx < STAGES.length - 1 && (
                              <button
                                onClick={() => handleStageChange(p.project_id, STAGES[idx + 1].key)}
                                className="px-2 py-1 text-[10px] rounded bg-blue-600/80 hover:bg-blue-600 text-white font-medium flex items-center gap-1 transition-colors ml-auto shadow-sm"
                                title={`Avansează în ${STAGES[idx + 1].label}`}
                              >
                                Avansează
                                <ArrowRight className="w-2.5 h-2.5" />
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}

                  {stageProjects.length === 0 && (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-800/80 rounded-lg">
                      Niciun proiect în această etapă
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Project Detail Modal */}
      {selectedProject && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-2xl max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
              <div className="flex items-center space-x-2">
                <span className="text-xs px-2 py-0.5 rounded bg-blue-900/60 border border-blue-700/60 text-blue-300 font-mono">
                  {selectedProject.project_id}
                </span>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-300 font-mono">
                  Etapa: {selectedProject.stage}
                </span>
              </div>
              <button
                onClick={() => setSelectedProject(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-4">
              <div>
                <h2 className="text-lg font-bold text-white mb-1">{selectedProject.title}</h2>
                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
                  <span className="flex items-center gap-1 text-slate-300">
                    <MapPin className="w-3.5 h-3.5 text-blue-400" />
                    Comuna {selectedProject.uat_name}, Jud. {selectedProject.county} (SIRUTA {selectedProject.siruta})
                  </span>
                  <span className="flex items-center gap-1 text-slate-300">
                    <User className="w-3.5 h-3.5 text-emerald-400" />
                    {selectedProject.project_lead}
                  </span>
                  {selectedProject.lead_phone && (
                    <span className="flex items-center gap-1 text-slate-400">
                      <Phone className="w-3.5 h-3.5 text-slate-500" />
                      {selectedProject.lead_phone}
                    </span>
                  )}
                </div>
              </div>

              {/* Financial Structure Breakdown */}
              <div className="bg-slate-950 p-3.5 rounded-lg border border-slate-800 space-y-2">
                <h4 className="text-xs font-semibold text-slate-200 uppercase tracking-wider">Structură Bugetară & Co-Finanțare</h4>
                <div className="grid grid-cols-3 gap-3">
                  <div className="bg-slate-900 p-2.5 rounded border border-slate-800">
                    <div className="text-[10px] text-slate-400">CAPEX Total Estimat</div>
                    <div className="text-sm font-bold text-amber-400 font-mono">
                      €{(selectedProject.estimated_capex_eur || 0).toLocaleString('ro-RO')}
                    </div>
                  </div>
                  <div className="bg-slate-900 p-2.5 rounded border border-slate-800">
                    <div className="text-[10px] text-slate-400">Echipamente CSR / Sponsorizări</div>
                    <div className="text-sm font-bold text-emerald-400 font-mono">
                      €{(selectedProject.csr_funded_eur || 0).toLocaleString('ro-RO')}
                    </div>
                  </div>
                  <div className="bg-slate-900 p-2.5 rounded border border-slate-800">
                    <div className="text-[10px] text-slate-400">Grant Nerambursabil Solicitat</div>
                    <div className="text-sm font-bold text-purple-400 font-mono">
                      €{(selectedProject.grant_requested_eur || 0).toLocaleString('ro-RO')}
                    </div>
                  </div>
                </div>
              </div>

              {/* Partner and Notes */}
              <div className="space-y-3">
                {selectedProject.partner_entity && (
                  <div className="text-xs">
                    <span className="text-slate-400">Entitate Parteneră: </span>
                    <span className="text-slate-200 font-medium">{selectedProject.partner_entity}</span>
                  </div>
                )}

                {selectedProject.notes && (
                  <div className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs text-slate-300">
                    <span className="font-semibold text-slate-400 block mb-1">Observații & Stadiu Teren:</span>
                    {selectedProject.notes}
                  </div>
                )}
              </div>

              {/* Stage Transition Control */}
              <div className="pt-2">
                <label className="block text-xs font-semibold text-slate-300 mb-2">Schimbă Etapa Proiectului:</label>
                <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
                  {STAGES.map((s) => (
                    <button
                      key={s.key}
                      onClick={() => handleStageChange(selectedProject.project_id, s.key)}
                      disabled={actionLoading}
                      className={`px-2 py-1.5 rounded text-[11px] font-medium transition-all ${
                        selectedProject.stage === s.key
                          ? 'bg-blue-600 text-white font-bold ring-2 ring-blue-400'
                          : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                      }`}
                    >
                      {s.label.split(' ')[0]}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="p-4 border-t border-slate-800 bg-slate-950 flex items-center justify-between">
              <button
                onClick={() => handleDeleteProject(selectedProject.project_id)}
                className="text-xs text-rose-400 hover:text-rose-300 flex items-center gap-1.5 px-3 py-1.5 rounded hover:bg-rose-950/30 transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Șterge Proiectul
              </button>

              <button
                onClick={() => setSelectedProject(null)}
                className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
              >
                Închide
              </button>
            </div>
          </div>
        </div>
      )}

      {/* New Project Creation Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-xl max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <Plus className="w-4 h-4 text-blue-400" />
                Înregistrare Proiect Nou în Pipeline
              </h2>
              <button
                onClick={() => setShowCreateModal(false)}
                className="p-1 rounded text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateSubmit} className="p-4 overflow-y-auto space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Titlu Proiect *</label>
                <input
                  type="text"
                  required
                  value={newProjectForm.title}
                  onChange={(e) => setNewProjectForm({ ...newProjectForm, title: e.target.value })}
                  placeholder="Ex: Electrificare Solară Off-Grid — Cătun Izolat"
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Cod SIRUTA *</label>
                  <input
                    type="number"
                    required
                    value={newProjectForm.siruta}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, siruta: e.target.value })}
                    placeholder="165620"
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Nume UAT</label>
                  <input
                    type="text"
                    value={newProjectForm.uat_name}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, uat_name: e.target.value })}
                    placeholder="Ex: Pungești"
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Județ</label>
                  <input
                    type="text"
                    value={newProjectForm.county}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, county: e.target.value })}
                    placeholder="Ex: Vaslui"
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Domeniu Tehnic</label>
                  <select
                    value={newProjectForm.intervention_type}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, intervention_type: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  >
                    <option value="OFFGRID_PV">Solar Off-Grid (SR EN 62124)</option>
                    <option value="SANITATION">Fitodepurare HSSF (NTPA-001/011)</option>
                    <option value="EDUCATION">EduPod Modular (ISO 6346)</option>
                    <option value="INTEGRATED">Integrat EWB-RO</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Etapă Inițială</label>
                  <select
                    value={newProjectForm.stage}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, stage: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  >
                    {STAGES.map((s) => (
                      <option key={s.key} value={s.key}>{s.label}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Inginer Responsabil *</label>
                  <input
                    type="text"
                    required
                    value={newProjectForm.project_lead}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, project_lead: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Telefon Contact</label>
                  <input
                    type="text"
                    value={newProjectForm.lead_phone}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, lead_phone: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Gospodării Țintă</label>
                  <input
                    type="number"
                    value={newProjectForm.target_households}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, target_households: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Locuitori Echiv. (PE)</label>
                  <input
                    type="number"
                    value={newProjectForm.target_pe}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, target_pe: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Elevi Beneficiari</label>
                  <input
                    type="number"
                    value={newProjectForm.target_students}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, target_students: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">CAPEX Estimat (€)</label>
                  <input
                    type="number"
                    value={newProjectForm.estimated_capex_eur}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, estimated_capex_eur: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Grant Solicitat (€)</label>
                  <input
                    type="number"
                    value={newProjectForm.grant_requested_eur}
                    onChange={(e) => setNewProjectForm({ ...newProjectForm, grant_requested_eur: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Observații / Context Teren</label>
                <textarea
                  rows={2}
                  value={newProjectForm.notes}
                  onChange={(e) => setNewProjectForm({ ...newProjectForm, notes: e.target.value })}
                  placeholder="Detalii despre drumul de acces, parteneriatul cu autoritățile locale..."
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-blue-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3 py-1.5 text-xs text-slate-400 hover:text-white"
                >
                  Anulează
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium shadow-lg shadow-blue-600/30"
                >
                  {actionLoading ? 'Se salvează...' : 'Înregistrează Proiect'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
