import { useEffect, useState } from 'react';
import { X, Users, Search, CheckCircle2, Loader2, AlertTriangle } from 'lucide-react';
import { api } from '../lib/api';

const STATUS_STYLES = {
  missing: { label: 'Missing', className: 'text-amber-300 bg-amber-500/10 border-amber-500/30' },
  located: { label: 'Located', className: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30' },
  reunited: { label: 'Reunited', className: 'text-sky-400 bg-sky-500/10 border-sky-500/30' },
};

const EMPTY_FORM = { name: '', age: '', home_city: '', last_seen_sector_id: '', contact_phone: '', description: '' };

const timeAgo = (iso) => {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  return hours < 24 ? `${hours} h ago` : new Date(iso).toLocaleDateString();
};

export const MissingPersonModal = ({ isOpen, onClose, sectors = [], canEdit = false }) => {
  const [activeTab, setActiveTab] = useState('search');
  const [searchQuery, setSearchQuery] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [submitted, setSubmitted] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Debounced search against the registry
  useEffect(() => {
    if (!isOpen || activeTab !== 'search') return undefined;
    let cancelled = false;
    const t = setTimeout(async () => {
      setSearching(true);
      try {
        const data = await api.searchMissingPersons(searchQuery.trim());
        if (!cancelled) {
          setResults(data);
          setSearchError(null);
        }
      } catch (err) {
        if (!cancelled) setSearchError(err.message);
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [isOpen, activeTab, searchQuery, refreshKey]);

  if (!isOpen) return null;

  const sectorName = (id) => sectors.find((s) => s.sector_id === id)?.sector_name || id || 'Unknown';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      const payload = {
        ...form,
        age: form.age === '' ? null : Number(form.age),
        last_seen_sector_id: form.last_seen_sector_id || null,
      };
      const person = await api.reportMissingPerson(payload);
      setSubmitted(person);
      setForm(EMPTY_FORM);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const updateStatus = async (person, status) => {
    const current_location =
      status === 'located' ? window.prompt('Where is the person now?', person.current_location || '') : undefined;
    if (status === 'located' && current_location === null) return;
    try {
      await api.updateMissingPerson(person.id, { status, ...(current_location ? { current_location } : {}) });
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setSearchError(err.message);
    }
  };

  const field = (key) => ({
    value: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-in fade-in">
      <div className="bg-[#0D131F] border border-slate-700/80 rounded-3xl max-w-xl w-full p-6 shadow-2xl space-y-5 text-slate-100 relative">
        <button
          onClick={onClose}
          aria-label="Close"
          className="absolute top-5 right-5 p-2 rounded-xl bg-slate-800/80 text-slate-400 hover:text-white hover:bg-slate-700 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center space-x-3.5 border-b border-slate-800 pb-4">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-amber-600 to-orange-600 flex items-center justify-center text-white shadow-lg shadow-amber-600/40">
            <Users className="w-6 h-6" />
          </div>
          <div>
            <h3 className="text-base font-bold text-white tracking-tight">Pilgrim Lost &amp; Found Registry</h3>
            <p className="text-xs text-slate-400 mt-0.5">Search and file missing-person reports across all sectors</p>
          </div>
        </div>

        <div className="flex bg-slate-900 p-1 rounded-xl border border-slate-800">
          {[
            ['search', 'Search Registry'],
            ['register', 'Report Missing Pilgrim'],
          ].map(([id, label]) => (
            <button
              key={id}
              onClick={() => {
                setActiveTab(id);
                setSubmitted(null);
              }}
              className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === id ? 'bg-slate-800 text-white shadow' : 'text-slate-400'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {activeTab === 'search' ? (
          <div className="space-y-3">
            <div className="relative">
              <input
                type="text"
                placeholder="Search by name, report ID or home city..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-4 py-2.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-amber-500 pr-10"
              />
              {searching ? (
                <Loader2 className="w-4 h-4 text-slate-400 absolute right-3.5 top-3 animate-spin" />
              ) : (
                <Search className="w-4 h-4 text-slate-400 absolute right-3.5 top-3" />
              )}
            </div>

            {searchError && (
              <div className="p-2.5 rounded-xl bg-red-950/70 border border-red-500/50 text-red-300 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4" />
                {searchError}
              </div>
            )}

            <div className="space-y-2.5 max-h-[50vh] overflow-y-auto pr-1">
              {!searching && results.length === 0 && !searchError && (
                <p className="text-xs text-slate-500 text-center py-6">No matching reports.</p>
              )}
              {results.map((p) => {
                const style = STATUS_STYLES[p.status] || STATUS_STYLES.missing;
                return (
                  <div key={p.id} className="p-3.5 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-xs text-white">
                        {p.name}
                        {p.age != null && ` (Age ${p.age})`}
                        <span className="ml-2 font-mono text-[10px] text-slate-500">MP-{p.id}</span>
                      </span>
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${style.className}`}>
                        {style.label}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {p.home_city && (
                        <>
                          From: <span className="text-slate-200">{p.home_city}</span> •{' '}
                        </>
                      )}
                      Last seen: {sectorName(p.last_seen_sector_id)} • Contact: {p.contact_phone}
                    </div>
                    <div className="text-[11px] font-medium flex items-center justify-between pt-1 border-t border-slate-800 gap-2">
                      <span className="text-emerald-400">{p.current_location ? `At: ${p.current_location}` : ''}</span>
                      <span className="flex items-center gap-2">
                        {canEdit && p.status === 'missing' && (
                          <button onClick={() => updateStatus(p, 'located')} className="text-emerald-300 hover:underline">
                            Mark located
                          </button>
                        )}
                        {canEdit && p.status === 'located' && (
                          <button onClick={() => updateStatus(p, 'reunited')} className="text-sky-300 hover:underline">
                            Mark reunited
                          </button>
                        )}
                        <span className="text-slate-500 font-mono text-[10px]">{timeAgo(p.updated_at)}</span>
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ) : submitted ? (
          <div className="p-4 rounded-2xl bg-emerald-950/60 border border-emerald-500/50 text-emerald-300 text-center space-y-2 text-xs">
            <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto" />
            <div className="font-bold">Report MP-{submitted.id} filed for {submitted.name}</div>
            <p className="text-[11px] text-slate-300">It is now searchable by every command-center operator.</p>
            <button onClick={() => setSubmitted(null)} className="text-emerald-200 underline">
              File another report
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3 text-xs">
            {!canEdit && (
              <p className="text-amber-300 text-[11px]">You are signed in with view-only access and cannot file reports.</p>
            )}
            <fieldset disabled={!canEdit || submitting} className="space-y-3">
              <div>
                <label htmlFor="mp-name" className="block text-slate-400 mb-1 font-semibold">
                  Missing person name
                </label>
                <input id="mp-name" type="text" required maxLength={128} {...field('name')}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="mp-age" className="block text-slate-400 mb-1 font-semibold">Approximate age</label>
                  <input id="mp-age" type="number" min={0} max={130} {...field('age')}
                    className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200" />
                </div>
                <div>
                  <label htmlFor="mp-city" className="block text-slate-400 mb-1 font-semibold">Home city</label>
                  <input id="mp-city" type="text" maxLength={128} {...field('home_city')}
                    className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200" />
                </div>
              </div>
              <div>
                <label htmlFor="mp-sector" className="block text-slate-400 mb-1 font-semibold">Last known sector</label>
                <select id="mp-sector" {...field('last_seen_sector_id')}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200">
                  <option value="">Unknown</option>
                  {sectors.map((s) => (
                    <option key={s.sector_id} value={s.sector_id}>
                      {s.sector_id}: {s.sector_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="mp-phone" className="block text-slate-400 mb-1 font-semibold">Contact phone number</label>
                <input id="mp-phone" type="tel" required pattern="[0-9+\s\(\)\-]{6,32}" placeholder="+91-XXXXXXXXXX"
                  {...field('contact_phone')}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200" />
              </div>
              <div>
                <label htmlFor="mp-desc" className="block text-slate-400 mb-1 font-semibold">Description (clothing, etc.)</label>
                <textarea id="mp-desc" rows={2} maxLength={2000} {...field('description')}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-200" />
              </div>
              {submitError && (
                <div className="p-2.5 rounded-xl bg-red-950/70 border border-red-500/50 text-red-300">{submitError}</div>
              )}
              <button type="submit"
                className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs uppercase tracking-wider transition-all disabled:opacity-50 flex items-center justify-center gap-2">
                {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
                File missing-person report
              </button>
            </fieldset>
          </form>
        )}
      </div>
    </div>
  );
};

export default MissingPersonModal;
