import { useCallback, useEffect, useState } from 'react';
import { BellRing, Check, Loader2 } from 'lucide-react';
import { api } from '../lib/api';

const POLL_MS = 3000;

const STYLE = {
  CROWD_CRITICAL: { label: 'CRUSH RISK', className: 'border-red-500/60 bg-red-950/60 text-red-100' },
  CROWD_EARLY_WARNING: { label: 'EARLY WARNING', className: 'border-amber-500/60 bg-amber-950/50 text-amber-100' },
  BIO_CLUSTER: { label: 'FEVER CLUSTER', className: 'border-purple-500/60 bg-purple-950/50 text-purple-100' },
};

const sinceText = (iso) => {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  return mins < 1 ? 'just now' : `${mins} min ago`;
};

/** Open alerts raised by the server. Unacknowledged alerts pulse until an operator takes ownership. */
export const AlertsBar = ({ canAcknowledge, onDispatch }) => {
  const [alerts, setAlerts] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setAlerts(await api.alerts());
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  const acknowledge = async (id) => {
    setBusyId(id);
    try {
      await api.acknowledgeAlert(id);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  if (!alerts.length && !error) return null;
  const unacked = alerts.filter((a) => !a.acknowledged_at).length;

  return (
    <section aria-label="Active alerts" className="w-full space-y-2">
      <div className="flex items-center gap-2 text-xs font-bold text-slate-300">
        <BellRing className={`w-4 h-4 ${unacked ? 'text-red-400 animate-pulse' : 'text-slate-400'}`} />
        <span>
          {alerts.length} active alert{alerts.length === 1 ? '' : 's'}
          {unacked ? ` · ${unacked} awaiting acknowledgement` : ' · all acknowledged'}
        </span>
        {error && <span className="text-red-300 font-normal">({error})</span>}
      </div>
      <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        {alerts.map((a) => {
          const style = STYLE[a.kind] || STYLE.CROWD_EARLY_WARNING;
          return (
            <div
              key={a.id}
              className={`rounded-xl border px-3 py-2 text-xs flex flex-col gap-1.5 ${style.className} ${
                a.acknowledged_at ? 'opacity-70' : 'ring-1 ring-offset-0 ring-red-400/40'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-black tracking-wide text-[10px]">
                  {style.label} · {a.sector_id}
                </span>
                <span className="text-[10px] opacity-80">{sinceText(a.created_at)}</span>
              </div>
              <p className="leading-snug">{a.message}</p>
              <div className="flex items-center gap-2 justify-end">
                {a.kind !== 'BIO_CLUSTER' && onDispatch && (
                  <button onClick={() => onDispatch(a.sector_id)} className="underline text-[11px] opacity-90 hover:opacity-100">
                    Plan ambulance route
                  </button>
                )}
                {a.acknowledged_at ? (
                  <span className="text-[11px] flex items-center gap-1 opacity-90">
                    <Check className="w-3.5 h-3.5" /> Acknowledged
                  </span>
                ) : (
                  <button
                    disabled={!canAcknowledge || busyId === a.id}
                    onClick={() => acknowledge(a.id)}
                    title={canAcknowledge ? undefined : 'View-only users cannot acknowledge alerts'}
                    className="px-2.5 py-1 rounded-lg bg-white/90 text-slate-900 font-bold text-[11px] disabled:opacity-40 flex items-center gap-1"
                  >
                    {busyId === a.id && <Loader2 className="w-3 h-3 animate-spin" />}
                    Acknowledge
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};

export default AlertsBar;
