import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import { CommandNavbar } from './components/CommandNavbar';
import { GISMap } from './components/GISMap';
import { KPIDashboard } from './components/KPIDashboard';
import { ActionToolbar } from './components/ActionToolbar';
import { SOSModal } from './components/SOSModal';
import { RedZonesModal } from './components/RedZonesModal';
import { CCTVModal } from './components/CCTVModal';
import { AnnouncementModal } from './components/AnnouncementModal';
import { FacilityModal } from './components/FacilityModal';
import { MissingPersonModal } from './components/MissingPersonModal';
import { HealthAlertsView } from './components/HealthAlertsView';
import { AnalyticsView } from './components/AnalyticsView';
import { ResourcesView } from './components/ResourcesView';
import { LoginScreen } from './components/LoginScreen';
import { AlertsBar } from './components/AlertsBar';
import { api, canOperate, clearSession, loadSession, onUnauthorized } from './lib/api';

const POLL_INTERVAL_MS = 3000;
const STALE_AFTER_MS = 15000;

export const App = () => {
  const [session, setSession] = useState(() => loadSession());
  const [sessionNotice, setSessionNotice] = useState(null);

  useEffect(
    () =>
      onUnauthorized(() => {
        setSession(null);
        setSessionNotice('Your session has expired. Please sign in again.');
      }),
    []
  );

  const handleLogout = useCallback(() => {
    clearSession();
    setSessionNotice(null);
    setSession(null);
  }, []);

  if (!session) {
    return (
      <LoginScreen
        notice={sessionNotice}
        onLoggedIn={(s) => {
          setSessionNotice(null);
          setSession(s);
        }}
      />
    );
  }
  return <CommandCenter user={session.user} onLogout={handleLogout} />;
};

const CommandCenter = ({ user, onLogout }) => {
  const [telemetry, setTelemetry] = useState(null);
  const [telemetryError, setTelemetryError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [activeTab, setActiveTab] = useState('live-map');
  const [activeCorridorRoute, setActiveCorridorRoute] = useState(null);

  // Modals
  const [sosModalOpen, setSosModalOpen] = useState(false);
  const [sosDefaultSector, setSosDefaultSector] = useState('SEC_01');
  const [redZonesModalOpen, setRedZonesModalOpen] = useState(false);
  const [cctvModalOpen, setCctvModalOpen] = useState(false);
  const [selectedCctv, setSelectedCctv] = useState(null);
  const [announcementModalOpen, setAnnouncementModalOpen] = useState(false);
  const [facilityModalOpen, setFacilityModalOpen] = useState(false);
  const [missingModalOpen, setMissingModalOpen] = useState(false);

  // Poll live telemetry; never show numbers that did not come from the server.
  useEffect(() => {
    let cancelled = false;
    let controller = null;
    let timer = null;

    const poll = async () => {
      controller = new AbortController();
      try {
        const data = await api.telemetry(controller.signal);
        if (cancelled) return;
        setTelemetry(data);
        setTelemetryError(null);
        setLastUpdated(Date.now());
      } catch (err) {
        if (cancelled || err?.name === 'AbortError') return;
        setTelemetryError(err.message);
      }
      if (!cancelled) timer = setTimeout(poll, POLL_INTERVAL_MS);
    };
    poll();

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller?.abort();
    };
  }, []);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);


  const sectors = telemetry?.sectors || [];
  const summary = telemetry?.summary || {};
  const isStale = lastUpdated !== null && now - lastUpdated > STALE_AFTER_MS;
  const operator = canOperate(user);

  const handleOpenSOS = (sectorId = 'SEC_01') => {
    setSosDefaultSector(sectorId);
    setSosModalOpen(true);
  };

  const handleOpenCCTV = (camera) => {
    setSelectedCctv(camera);
    setCctvModalOpen(true);
  };

  return (
    <div className="min-h-screen bg-[#070B13] text-slate-100 font-sans antialiased selection:bg-rose-500 selection:text-white flex flex-col w-full">
      {/* ------------------------------------------------------------- */}
      {/* 1. Top Navbar                                                 */}
      {/* ------------------------------------------------------------- */}
      <CommandNavbar 
        activeTab={activeTab} 
        onTabChange={(tabId) => setActiveTab(tabId)} 
        redAlertCount={summary.active_red_alerts ?? 0}
        user={user}
        onLogout={onLogout}
      />

      {(telemetryError || isStale) && telemetry && (
        <div role="alert" className="mx-3 sm:mx-4 mt-3 p-2.5 rounded-xl bg-red-950/70 border border-red-500/50 text-red-200 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>
            Live telemetry interrupted{telemetryError ? `: ${telemetryError}` : ''}. Figures below are from{' '}
            {new Date(lastUpdated).toLocaleTimeString()} and may be out of date.
          </span>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* 2. Main Dynamic Content Switcher                              */}
      {/* ------------------------------------------------------------- */}
      <main className="flex-1 w-full flex flex-col p-3 sm:p-4 space-y-3.5 max-w-[1920px] mx-auto">
        {!telemetry && (
          <div className="flex-1 flex flex-col items-center justify-center gap-3 py-32 text-sm text-slate-400">
            {telemetryError ? (
              <>
                <AlertTriangle className="w-6 h-6 text-red-400" />
                <span className="text-red-300">{telemetryError}</span>
                <span className="text-xs">Retrying every {POLL_INTERVAL_MS / 1000} seconds...</span>
              </>
            ) : (
              <>
                <Loader2 className="w-6 h-6 animate-spin text-cyan-400" />
                <span>Connecting to live telemetry...</span>
              </>
            )}
          </div>
        )}

        {telemetry && activeTab === 'live-map' && (
          <>
            <AlertsBar canAcknowledge={operator} onDispatch={handleOpenSOS} />

            {/* Leaflet Satellite Map with all overlays */}
            <div className="w-full flex-1 min-h-[580px] lg:min-h-[620px]">
              <GISMap
                sectors={sectors}
                greenCorridorRoute={activeCorridorRoute}
                onTriggerSOS={handleOpenSOS}
                onOpenCCTV={handleOpenCCTV}
                onSelectSector={(sec) => {
                  handleOpenSOS(sec.id);
                }}
              />
            </div>

            {/* Bottom Dashboard (Two Rows of Glassmorphic Cards) */}
            <div className="w-full space-y-3">
              {/* Row 1: 6 KPI Telemetry Cards */}
              <KPIDashboard
                summary={summary}
                sectors={sectors}
                onViewRedZoneDetails={() => setRedZonesModalOpen(true)}
              />

              {/* Row 2: 5 Interactive Action Trigger Cards */}
              <ActionToolbar
                onTriggerSOS={() => handleOpenSOS('SEC_01')}
                onFindFacility={() => setFacilityModalOpen(true)}
                onSafeRoutes={() => handleOpenSOS('SEC_02')}
                onOpenAnnouncements={() => setAnnouncementModalOpen(true)}
                onMissingPerson={() => setMissingModalOpen(true)}
              />
            </div>
          </>
        )}

        {/* Health & Alerts Tab View */}
        {telemetry && activeTab === 'health-alerts' && (
          <HealthAlertsView summary={summary} sectors={sectors} />
        )}

        {/* Analytics Tab View */}
        {telemetry && activeTab === 'analytics' && (
          <AnalyticsView summary={summary} sectors={sectors} />
        )}

        {/* Resources Tab View */}
        {telemetry && activeTab === 'resources' && (
          <ResourcesView />
        )}
      </main>

      {/* ------------------------------------------------------------- */}
      {/* 3. Interactive Modals                                         */}
      {/* ------------------------------------------------------------- */}
      <SOSModal
        isOpen={sosModalOpen}
        onClose={() => setSosModalOpen(false)}
        sectors={sectors}
        canDispatch={operator}
        defaultOriginSector={sosDefaultSector}
        onRouteCalculated={(route) => setActiveCorridorRoute(route)}
      />

      <RedZonesModal
        isOpen={redZonesModalOpen}
        onClose={() => setRedZonesModalOpen(false)}
        sectors={sectors}
        onDispatchSector={(sectorId) => handleOpenSOS(sectorId)}
      />

      <CCTVModal
        isOpen={cctvModalOpen}
        onClose={() => setCctvModalOpen(false)}
        camera={selectedCctv}
        onTriggerSOS={(secId) => {
          setCctvModalOpen(false);
          handleOpenSOS(secId || 'SEC_02');
        }}
      />

      <AnnouncementModal
        isOpen={announcementModalOpen}
        onClose={() => setAnnouncementModalOpen(false)}
      />

      <FacilityModal
        isOpen={facilityModalOpen}
        onClose={() => setFacilityModalOpen(false)}
      />

      <MissingPersonModal
        isOpen={missingModalOpen}
        sectors={sectors}
        canEdit={operator}
        onClose={() => setMissingModalOpen(false)}
      />
    </div>
  );
};

export default App;
