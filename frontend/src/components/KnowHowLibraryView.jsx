import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Search,
  Filter,
  Award,
  FileText,
  User,
  MapPin,
  Calendar,
  MessageSquare,
  Plus,
  X,
  ExternalLink,
  ChevronRight,
  ShieldCheck,
  Zap,
  Droplets,
  GraduationCap,
  Scale,
  RefreshCw,
  Tag
} from 'lucide-react';

const CATEGORIES = [
  { key: 'ALL', label: 'Toate Ghidurile', icon: BookOpen },
  { key: 'SOLAR_BESS', label: 'Solar & BESS (SR EN 62124)', icon: Zap, color: 'text-amber-400 bg-amber-950/40 border-amber-800/60' },
  { key: 'WATER_SANITATION', label: 'Fitodepurare (NTPA-001)', icon: Droplets, color: 'text-cyan-400 bg-cyan-950/40 border-cyan-800/60' },
  { key: 'EDUPOD', label: 'EduPod Modular (ISO 6346)', icon: GraduationCap, color: 'text-emerald-400 bg-emerald-950/40 border-emerald-800/60' },
  { key: 'LEGAL_PERMITTING', label: 'Legislație & UAT (Legea 50)', icon: Scale, color: 'text-purple-400 bg-purple-950/40 border-purple-800/60' },
];

export default function KnowHowLibraryView({ apiBaseUrl = '' }) {
  const [articles, setArticles] = useState([]);
  const [fieldNotes, setFieldNotes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [search, setSearch] = useState('');
  
  // Modals
  const [selectedArticle, setSelectedArticle] = useState(null);
  const [articleLoading, setArticleLoading] = useState(false);
  const [showNoteModal, setShowNoteModal] = useState(false);
  const [noteSubmitting, setNoteSubmitting] = useState(false);

  // Field note form
  const [noteForm, setNoteForm] = useState({
    author_name: '',
    qualification: 'Inginer Energetician / Voluntar EWB',
    county: 'Vaslui',
    title: '',
    note_text: '',
  });

  const fetchData = async () => {
    try {
      setLoading(true);
      const [articlesRes, notesRes] = await Promise.all([
        fetch(`${apiBaseUrl}/api/v1/knowhow/articles`),
        fetch(`${apiBaseUrl}/api/v1/knowhow/notes`),
      ]);

      if (articlesRes.ok) setArticles(await articlesRes.json());
      if (notesRes.ok) setFieldNotes(await notesRes.json());
    } catch (err) {
      console.error('Failed to load know-how repository:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleOpenArticle = async (articleId) => {
    try {
      setArticleLoading(true);
      const res = await fetch(`${apiBaseUrl}/api/v1/knowhow/articles/${articleId}`);
      if (res.ok) {
        setSelectedArticle(await res.json());
      }
    } catch (err) {
      console.error('Failed to fetch full article:', err);
    } finally {
      setArticleLoading(false);
    }
  };

  const handleCreateNote = async (e) => {
    e.preventDefault();
    try {
      setNoteSubmitting(true);
      const res = await fetch(`${apiBaseUrl}/api/v1/knowhow/notes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(noteForm),
      });

      if (res.ok) {
        setShowNoteModal(false);
        setNoteForm({
          author_name: '',
          qualification: 'Inginer Energetician / Voluntar EWB',
          county: 'Vaslui',
          title: '',
          note_text: '',
        });
        const notesRes = await fetch(`${apiBaseUrl}/api/v1/knowhow/notes`);
        if (notesRes.ok) setFieldNotes(await notesRes.json());
      }
    } catch (err) {
      console.error('Failed to submit field note:', err);
    } finally {
      setNoteSubmitting(false);
    }
  };

  const filteredArticles = articles.filter((a) => {
    const matchesCategory =
      selectedCategory === 'ALL' ||
      a.category === selectedCategory ||
      (selectedCategory === 'EDUPOD' && (a.category === 'EDUPOD' || a.category === 'EDUPOD_MODULAR'));

    const matchesSearch =
      a.title.toLowerCase().includes(search.toLowerCase()) ||
      a.normative_ref.toLowerCase().includes(search.toLowerCase()) ||
      a.summary.toLowerCase().includes(search.toLowerCase());
    return matchesCategory && matchesSearch;
  });

  return (
    <div className="flex flex-col h-full bg-slate-950 text-slate-100 overflow-hidden">
      {/* Top Header */}
      <div className="p-4 bg-slate-900/90 border-b border-slate-800 backdrop-blur shrink-0 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-emerald-600 to-teal-600 flex items-center justify-center shadow-lg shadow-emerald-900/30">
              <BookOpen className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                EWB-RO Technical Standards & Know-How Library
                <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-900/60 border border-emerald-700/60 text-emerald-300 font-mono">
                  SOTA Românesc
                </span>
              </h1>
              <p className="text-xs text-slate-400">
                Bază de cunoștințe inginerești, normative oficiale (SR EN, NTPA, I7, Legea 50) și lecții învățate din teren
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={fetchData}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
              title="Reîmprospătează"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={() => setShowNoteModal(true)}
              className="px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs flex items-center gap-1.5 shadow-lg shadow-emerald-600/20 transition-all"
            >
              <Plus className="w-4 h-4" />
              Adaugă Notă de Teren
            </button>
          </div>
        </div>

        {/* Category Filter Pills & Search */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((c) => {
              const IconComp = c.icon;
              const isActive = selectedCategory === c.key;
              return (
                <button
                  key={c.key}
                  onClick={() => setSelectedCategory(c.key)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
                    isActive
                      ? 'bg-emerald-600 text-white shadow-md shadow-emerald-600/20'
                      : 'bg-slate-900 text-slate-400 hover:text-slate-200 border border-slate-800'
                  }`}
                >
                  <IconComp className="w-3.5 h-3.5" />
                  {c.label}
                </button>
              );
            })}
          </div>

          <div className="relative min-w-[220px]">
            <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="Caută în normative și ghiduri..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
          </div>
        </div>
      </div>

      {/* Main Two-Column Layout: Standards Catalog + Volunteer Field Notes */}
      <div className="flex-1 overflow-y-auto p-4 grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left 2 Columns: Authoritative Engineering Articles */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-200 flex items-center gap-2">
              <Award className="w-4 h-4 text-emerald-400" />
              Standarde Inginerești & Ghiduri Tehnice Atestate ({filteredArticles.length})
            </h2>
            <span className="text-[11px] text-slate-500">Avizate de Comisiile Tehnice EWB-RO</span>
          </div>

          <div className="space-y-3">
            {filteredArticles.map((art) => (
              <div
                key={art.article_id}
                onClick={() => handleOpenArticle(art.article_id)}
                className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 hover:border-slate-700 transition-all shadow-md cursor-pointer hover:bg-slate-900 group"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[10px] px-2 py-0.5 rounded font-mono font-bold bg-slate-800 border border-slate-700 text-slate-300">
                        {art.article_id}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded font-semibold bg-emerald-950/60 border border-emerald-800/60 text-emerald-300">
                        {art.normative_ref}
                      </span>
                    </div>

                    <h3 className="text-sm font-bold text-white group-hover:text-emerald-400 transition-colors">
                      {art.title}
                    </h3>
                  </div>

                  <ChevronRight className="w-5 h-5 text-slate-600 group-hover:text-emerald-400 group-hover:translate-x-0.5 transition-all shrink-0" />
                </div>

                <p className="mt-2 text-xs text-slate-400 line-clamp-3 leading-relaxed">
                  {art.summary}
                </p>

                <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-500">
                  <span className="flex items-center gap-1 text-slate-400">
                    <User className="w-3.5 h-3.5 text-slate-500" />
                    {art.author}
                  </span>
                  <span className="text-emerald-400 font-medium text-[11px] flex items-center gap-1">
                    Consultă Standardul &rarr;
                  </span>
                </div>
              </div>
            ))}

            {filteredArticles.length === 0 && (
              <div className="p-8 text-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-xl">
                Niciun standard găsit conform filtrului selectat.
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Peer-Reviewed Volunteer Field Notes */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-200 flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-cyan-400" />
              Note din Teren & Lecții Învățate ({fieldNotes.length})
            </h2>
          </div>

          <div className="space-y-3">
            {fieldNotes.map((note) => (
              <div
                key={note.note_id}
                className="bg-slate-900/60 border border-slate-800/90 rounded-xl p-3.5 space-y-2 shadow-sm"
              >
                <div className="flex items-center justify-between text-[10px]">
                  <span className="font-mono text-purple-400 font-semibold">{note.note_id}</span>
                  <span className="flex items-center gap-1 text-slate-400">
                    <MapPin className="w-3 h-3 text-emerald-400" />
                    Jud. {note.county}
                  </span>
                </div>

                <h4 className="text-xs font-bold text-slate-100">{note.title}</h4>

                <p className="text-xs text-slate-300 leading-relaxed bg-slate-950/60 p-2.5 rounded-lg border border-slate-800/50">
                  {note.note_text}
                </p>

                <div className="flex items-center justify-between pt-1 text-[10px] text-slate-500">
                  <span className="font-medium text-slate-400">{note.author_name}</span>
                  <span className="italic">{note.qualification}</span>
                </div>
              </div>
            ))}

            {fieldNotes.length === 0 && (
              <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-xl">
                Nicio notă de teren înregistrată încă.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Article Reader Modal */}
      {selectedArticle && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-4xl max-h-[92vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
              <div className="space-y-1">
                <div className="flex items-center space-x-2">
                  <span className="text-xs px-2 py-0.5 rounded bg-emerald-950 border border-emerald-800 text-emerald-300 font-mono font-bold">
                    {selectedArticle.article_id}
                  </span>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-300 font-semibold">
                    {selectedArticle.normative_ref}
                  </span>
                </div>
                <h2 className="text-base font-bold text-white">{selectedArticle.title}</h2>
              </div>
              <button
                onClick={() => setSelectedArticle(null)}
                className="p-1 rounded text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-4 text-slate-200 text-xs leading-relaxed font-sans prose prose-invert max-w-none">
              <div className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-slate-300 font-mono text-[11px]">
                <span className="text-emerald-400 font-bold block mb-1">Autor / Responsabil Tehnic:</span>
                {selectedArticle.author}
              </div>

              {/* Rendered content */}
              <div className="whitespace-pre-wrap font-sans text-xs text-slate-300 leading-relaxed bg-slate-950 p-4 rounded-xl border border-slate-800">
                {selectedArticle.content_markdown}
              </div>
            </div>

            <div className="p-4 border-t border-slate-800 bg-slate-950 flex justify-end">
              <button
                onClick={() => setSelectedArticle(null)}
                className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
              >
                Închide Fereastra
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add Field Note Modal */}
      {showNoteModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-lg flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <Plus className="w-4 h-4 text-emerald-400" />
                Înregistrare Observație / Notă de Teren
              </h2>
              <button
                onClick={() => setShowNoteModal(false)}
                className="p-1 rounded text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateNote} className="p-4 overflow-y-auto space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Nume Voluntar / Inginer *</label>
                  <input
                    type="text"
                    required
                    value={noteForm.author_name}
                    onChange={(e) => setNoteForm({ ...noteForm, author_name: e.target.value })}
                    placeholder="Ex: Ing. Radu Popa"
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Județ Desfășurare</label>
                  <input
                    type="text"
                    required
                    value={noteForm.county}
                    onChange={(e) => setNoteForm({ ...noteForm, county: e.target.value })}
                    placeholder="Ex: Vaslui"
                    className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Calificare / Rol EWB</label>
                <input
                  type="text"
                  required
                  value={noteForm.qualification}
                  onChange={(e) => setNoteForm({ ...noteForm, qualification: e.target.value })}
                  placeholder="Ex: Inginer Electromecanic, Student Master UNSTPB"
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Titlu Observație *</label>
                <input
                  type="text"
                  required
                  value={noteForm.title}
                  onChange={(e) => setNoteForm({ ...noteForm, title: e.target.value })}
                  placeholder="Ex: Particularități priză de pământ pe sol argilos"
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Detalii Tehnice & Lecții Învățate *</label>
                <textarea
                  required
                  rows={4}
                  value={noteForm.note_text}
                  onChange={(e) => setNoteForm({ ...noteForm, note_text: e.target.value })}
                  placeholder="Descrie problema întâlnită pe șantier și soluția inginerească aplicată..."
                  className="w-full px-3 py-1.5 text-xs bg-slate-950 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowNoteModal(false)}
                  className="px-3 py-1.5 text-xs text-slate-400 hover:text-white"
                >
                  Anulează
                </button>
                <button
                  type="submit"
                  disabled={noteSubmitting}
                  className="px-4 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-medium shadow-lg shadow-emerald-600/30"
                >
                  {noteSubmitting ? 'Se publică...' : 'Publică Nota de Teren'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
