import { StatusBadge } from "../components/StatusBadge";
import type { BandMessage, DashboardStats, MemoryStatus } from "../types/api";
import { cleanRawText, formatCategory, formatTimestamp, truncateId } from "../utils/formatters";

interface Props {
  stats: DashboardStats | null;
  memoryStatus: MemoryStatus | null;
  bandMessages: BandMessage[];
  refreshing?: boolean;
  onSelectIncident: (id: string) => void;
  onNavigate: (tab: "pipelines" | "incidents" | "compare" | "memory") => void;
  onRefresh: () => void;
}

export function OverviewPage({
  stats,
  memoryStatus,
  bandMessages,
  refreshing = false,
  onSelectIncident,
  onNavigate,
  onRefresh,
}: Props) {
  if (!stats) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--text-muted)" }}>Loading PipelineMind overview…</p>
      </div>
    );
  }

  const recentSystemEvents = [
    ...(memoryStatus?.recent_operations || []).slice(0, 4).map((op) => ({
      id: `mem-${op.id}`,
      source: "Hindsight",
      action: op.operation,
      status: op.status,
      detail:
        op.error_message ||
        `${op.operation} (${op.result_count} result${op.result_count === 1 ? "" : "s"}) — ${cleanRawText(op.query_or_summary).slice(0, 110)}`,
      timestamp: op.created_at,
    })),
    ...bandMessages.slice(-4).map((msg) => ({
      id: `band-${msg.id}`,
      source: "Band AI",
      action: msg.action_taken || msg.sender_type.toUpperCase(),
      status: msg.retained_in_hindsight ? "RETAINED" : "SUCCESS",
      detail: `${msg.sender_name}: ${cleanRawText(msg.content).slice(0, 110)}`,
      timestamp: msg.created_at,
    })),
  ]
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
    .slice(0, 6);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Overview</h1>
          <p className="page-subtitle">
            PipelineMind AI diagnoses ETL/ELT failures, recalls past verified fixes from Hindsight
            memory, and learns from engineer feedback in Band AI.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn" onClick={() => onNavigate("pipelines")}>
            Manage Pipelines
          </button>
          <button className="btn btn-primary" disabled={refreshing} onClick={onRefresh}>
            {refreshing ? "Refreshing…" : "Refresh Status"}
          </button>
        </div>
      </div>

      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-label">Pipelines</div>
          <div className="stat-value">{stats.total_pipelines}</div>
          <div className="stat-hint">Configured ETL/ELT workflows</div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">Open Incidents</div>
          <div
            className="stat-value"
            style={{ color: stats.active_failures > 0 ? "var(--danger)" : "var(--success)" }}
          >
            {stats.active_failures}
          </div>
          <div className="stat-hint">Unresolved or under investigation</div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">Resolved Incidents</div>
          <div className="stat-value" style={{ color: "var(--success)" }}>
            {stats.resolved_incidents}
          </div>
          <div className="stat-hint">
            {stats.verified_resolutions} verified by simulation or engineer
          </div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">Retained Lessons</div>
          <div className="stat-value" style={{ color: "var(--accent)" }}>
            {stats.hindsight_retained_count}
          </div>
          <div className="stat-hint">
            {stats.memory_assisted_recommendations} memory-assisted recommendation(s)
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="header-row" style={{ marginBottom: 10 }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              Hindsight Long-Term Memory
            </h3>
            <StatusBadge value={memoryStatus?.configured ? "CONFIGURED" : "UNAVAILABLE"} />
          </div>
          <p className="card-description">
            Stores and retrieves past pipeline failures, failed troubleshooting actions, and verified
            fixes.
          </p>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Memory Bank</span>
              <span className="kv-value">
                <code>{memoryStatus?.bank_id || "—"}</code>
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">AI Reasoning Engine</span>
              <span className="kv-value">
                {memoryStatus?.groq_configured ? "Groq LLM Active" : "Deterministic Fallback"}
              </span>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="header-row" style={{ marginBottom: 10 }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              Band AI Collaboration Agent
            </h3>
            <StatusBadge
              value={
                memoryStatus?.band_worker?.status ||
                (memoryStatus?.band_configured ? "DISCONNECTED" : "UNCONFIGURED")
              }
            />
          </div>
          <p className="card-description">
            Connects operators in a Band room to investigate incidents and submit verified fixes.
          </p>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Agent Name</span>
              <span className="kv-value">
                {memoryStatus?.band_worker?.agent_name || "Not connected"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Room Subscription</span>
              <span className="kv-value" title={memoryStatus?.band_worker?.room_id || ""}>
                {memoryStatus?.band_worker?.room_subscribed
                  ? `Subscribed (${truncateId(memoryStatus.band_worker.room_id)})`
                  : "Not subscribed"}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="header-row" style={{ marginBottom: 10 }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              Recent Incidents
            </h3>
            <button className="btn btn-sm" onClick={() => onNavigate("incidents")}>
              View All ({stats.total_incidents})
            </button>
          </div>
          {stats.recent_activity.length === 0 ? (
            <p style={{ color: "var(--text-muted)", margin: 0 }}>
              No incidents recorded yet. Run a pipeline simulation to generate an incident.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Incident</th>
                    <th>Pipeline</th>
                    <th>Category</th>
                    <th>Status</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.recent_activity.map((item) => (
                    <tr
                      key={item.incident_id}
                      className="table-row-clickable"
                      onClick={() => onSelectIncident(item.incident_id)}
                    >
                      <td>
                        <strong>{item.incident_code}</strong>
                        <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                          {item.title}
                        </div>
                      </td>
                      <td>{item.pipeline_name}</td>
                      <td>{formatCategory(item.detected_category)}</td>
                      <td>
                        <StatusBadge value={item.status} />
                      </td>
                      <td style={{ whiteSpace: "nowrap", fontSize: "0.82rem", color: "var(--text-muted)" }}>
                        {formatTimestamp(item.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <div className="header-row" style={{ marginBottom: 10 }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              Recent System Activity
            </h3>
            <button className="btn btn-sm" onClick={() => onNavigate("memory")}>
              Inspect Logs
            </button>
          </div>
          {recentSystemEvents.length === 0 ? (
            <p style={{ color: "var(--text-muted)", margin: 0 }}>
              No Hindsight memory or Band room activity recorded yet.
            </p>
          ) : (
            <div className="form-stack">
              {recentSystemEvents.map((ev) => (
                <div
                  key={ev.id}
                  style={{
                    paddingBottom: 10,
                    borderBottom: "1px solid var(--border-subtle)",
                  }}
                >
                  <div className="header-row" style={{ marginBottom: 4 }}>
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <strong>{ev.source}</strong>
                      <StatusBadge value={ev.status} />
                    </div>
                    <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                      {formatTimestamp(ev.timestamp)}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.86rem", color: "var(--text-secondary)", overflowWrap: "anywhere" }}>
                    {ev.detail}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
