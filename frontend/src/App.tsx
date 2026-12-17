import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api/client";
import { ComparePage } from "./pages/ComparePage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { MemoryBandPage } from "./pages/MemoryBandPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PipelinesPage } from "./pages/PipelinesPage";
import type {
  BandMessage,
  DashboardStats,
  IncidentDetail,
  IncidentSummary,
  MemoryStatus,
  Pipeline,
} from "./types/api";

type Tab = "overview" | "pipelines" | "incidents" | "compare" | "memory";

export function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [pipelines, setPipelines] = useState<Pipeline[]>([]);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [selectedIncident, setSelectedIncident] = useState<IncidentDetail | null>(null);
  const [memoryStatus, setMemoryStatus] = useState<MemoryStatus | null>(null);
  const [bandMessages, setBandMessages] = useState<BandMessage[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectReqRef = useRef(0);
  const refreshReqRef = useRef(0);

  const refreshAll = useCallback(async () => {
    const reqId = ++refreshReqRef.current;
    setRefreshing(true);
    try {
      setError(null);
      const [d, p, inc, mem, band] = await Promise.all([
        api.getDashboard(),
        api.getPipelines(),
        api.getIncidents(),
        api.getMemoryStatus(),
        api.getBandMessages(),
      ]);
      if (reqId !== refreshReqRef.current) return;
      setStats(d);
      setPipelines(p);
      setIncidents(inc);
      setMemoryStatus(mem);
      setBandMessages(band);
    } catch (err) {
      if (reqId !== refreshReqRef.current) return;
      setError(
        err instanceof Error
          ? `Backend error: ${err.message}`
          : "Failed to load data from FastAPI backend."
      );
    } finally {
      if (reqId === refreshReqRef.current) {
        setRefreshing(false);
      }
    }
  }, []);

  const selectIncident = useCallback(async (id: string) => {
    const reqId = ++selectReqRef.current;
    try {
      setError(null);
      const detail = await api.getIncident(id);
      if (reqId !== selectReqRef.current) return;
      setSelectedIncident(detail);
      setTab("incidents");
    } catch (err) {
      if (reqId !== selectReqRef.current) return;
      setError(
        err instanceof Error
          ? `Could not load incident details: ${err.message}`
          : "Could not load incident details."
      );
    }
  }, []);

  const handleNavigate = useCallback(
    (nextTab: Tab) => {
      setTab(nextTab);
      if (nextTab === "overview" || nextTab === "memory") {
        void refreshAll();
      }
    },
    [refreshAll]
  );

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const openIncidentsCount = incidents.filter((i) => i.status !== "RESOLVED").length;
  const bandState = memoryStatus?.band_worker?.status || "DISCONNECTED";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand">PipelineMind AI</div>
          <div className="brand-sub">ETL Incident Memory &amp; Triage</div>
        </div>

        <button
          className={`nav-btn ${tab === "overview" ? "active" : ""}`}
          onClick={() => handleNavigate("overview")}
        >
          <span>Overview</span>
        </button>
        <button
          className={`nav-btn ${tab === "pipelines" ? "active" : ""}`}
          onClick={() => handleNavigate("pipelines")}
        >
          <span>Pipelines</span>
          <span className="nav-count">{pipelines.length}</span>
        </button>
        <button
          className={`nav-btn ${tab === "incidents" ? "active" : ""}`}
          onClick={() => handleNavigate("incidents")}
        >
          <span>Incidents</span>
          <span className="nav-count">{openIncidentsCount}</span>
        </button>
        <button
          className={`nav-btn ${tab === "compare" ? "active" : ""}`}
          onClick={() => handleNavigate("compare")}
        >
          <span>Compare Memory</span>
        </button>
        <button
          className={`nav-btn ${tab === "memory" ? "active" : ""}`}
          onClick={() => handleNavigate("memory")}
        >
          <span>Memory &amp; Band</span>
        </button>

        <div className="sidebar-status">
          <div className="sidebar-status-row">
            <span>
              <span
                className={`status-dot ${memoryStatus?.configured ? "dot-green" : "dot-amber"}`}
              />
              Hindsight
            </span>
            <span>{memoryStatus?.configured ? "Ready" : "Unavailable"}</span>
          </div>
          <div className="sidebar-status-row">
            <span>
              <span
                className={`status-dot ${
                  bandState === "CONNECTED"
                    ? "dot-green"
                    : bandState === "ERROR"
                      ? "dot-red"
                      : "dot-amber"
                }`}
              />
              Band Agent
            </span>
            <span>{bandState === "CONNECTED" ? "Online" : bandState.toLowerCase()}</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        {error && <div className="alert alert-error">{error}</div>}

        {tab === "overview" && (
          <OverviewPage
            stats={stats}
            memoryStatus={memoryStatus}
            bandMessages={bandMessages}
            refreshing={refreshing}
            onSelectIncident={(id) => void selectIncident(id)}
            onNavigate={(nextTab) => handleNavigate(nextTab)}
            onRefresh={() => void refreshAll()}
          />
        )}
        {tab === "pipelines" && (
          <PipelinesPage
            pipelines={pipelines}
            incidents={incidents}
            onRefresh={refreshAll}
            onOpenIncident={(id) => void selectIncident(id)}
          />
        )}
        {tab === "incidents" && (
          <IncidentsPage
            incidents={incidents}
            selectedIncident={selectedIncident}
            onSelectIncident={selectIncident}
            onRefresh={refreshAll}
          />
        )}
        {tab === "compare" && <ComparePage incidents={incidents} />}
        {tab === "memory" && (
          <MemoryBandPage
            memoryStatus={memoryStatus}
            bandMessages={bandMessages}
            incidents={incidents}
            refreshing={refreshing}
            onSelectIncident={(id) => void selectIncident(id)}
            onRefresh={refreshAll}
          />
        )}
      </main>
    </div>
  );
}
export default App;
