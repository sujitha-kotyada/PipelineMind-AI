import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { LogViewer } from "../components/LogViewer";
import { StatusBadge } from "../components/StatusBadge";
import type { IncidentSummary, Pipeline, PipelineRun } from "../types/api";
import { extractHumanConfigPairs, formatTimestamp } from "../utils/formatters";

interface Props {
  pipelines: Pipeline[];
  incidents: IncidentSummary[];
  onRefresh: () => Promise<void>;
  onOpenIncident: (incidentId: string) => void;
}

const SCENARIO_OPTIONS: Record<string, Array<{ key: string; label: string }>> = {
  customer_etl: [
    { key: "customer_schema_mismatch", label: "Renamed Source Column (customer_name → full_name)" },
    { key: "healthy_run", label: "Healthy Pipeline Run" },
  ],
  orders_etl: [
    { key: "orders_schema_mismatch", label: "Renamed Source Field (order_total_cents → total_amount_cents)" },
    { key: "orders_upstream_api_change", label: "Changed Condition: Upstream API v3 + HTTP 429" },
    { key: "healthy_run", label: "Healthy Pipeline Run" },
  ],
  billing_elt: [
    { key: "billing_missing_data", label: "Missing Daily Partition Data (0 rows)" },
    { key: "healthy_run", label: "Healthy Pipeline Run" },
  ],
  inventory_etl: [
    { key: "inventory_resource_timeout", label: "Warehouse Query Timeout (300s limit)" },
    { key: "healthy_run", label: "Healthy Pipeline Run" },
  ],
};

export function PipelinesPage({ pipelines, incidents, onRefresh, onOpenIncident }: Props) {
  const [selectedScenarios, setSelectedScenarios] = useState<Record<string, string>>({});
  const [latestRuns, setLatestRuns] = useState<Record<string, PipelineRun | null>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ kind: "info" | "error" | "success"; text: string } | null>(null);
  const [lastRunLogs, setLastRunLogs] = useState<{ pipelineId: string; pipelineName: string; logs: string } | null>(null);
  const runsReqRef = useRef(0);

  useEffect(() => {
    const reqId = ++runsReqRef.current;
    const loadRuns = async () => {
      if (pipelines.length === 0) return;
      const details = await Promise.allSettled(pipelines.map((p) => api.getPipeline(p.id)));
      if (reqId !== runsReqRef.current) return;
      const next: Record<string, PipelineRun | null> = {};
      details.forEach((result, idx) => {
        const pid = pipelines[idx].id;
        if (result.status === "fulfilled" && result.value.runs && result.value.runs.length > 0) {
          next[pid] = result.value.runs[0];
        } else {
          next[pid] = null;
        }
      });
      setLatestRuns(next);
    };
    void loadRuns();
  }, [pipelines]);

  const sortedPipelines = [...pipelines].sort((a, b) => {
    if (a.status === "FAILED" && b.status !== "FAILED") return -1;
    if (a.status !== "FAILED" && b.status === "FAILED") return 1;
    return a.name.localeCompare(b.name);
  });

  const runSimulation = async (pipeline: Pipeline) => {
    setBusyId(pipeline.id);
    setFeedback(null);
    try {
      const chosen = selectedScenarios[pipeline.id];
      const res = await api.simulatePipeline(pipeline.id, chosen, true);
      setLastRunLogs({ pipelineId: pipeline.id, pipelineName: pipeline.name, logs: res.run.logs });
      await onRefresh();
      if (res.incident) {
        setFeedback({
          kind: "error",
          text: `${pipeline.name} failed and opened ${res.incident.incident_code}. Click the incident badge on the card to investigate.`,
        });
      } else {
        setFeedback({
          kind: "success",
          text: `${pipeline.name} completed successfully (${res.run.rows_processed.toLocaleString()} rows loaded).`,
        });
      }
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Simulation request failed.",
      });
    } finally {
      setBusyId(null);
    }
  };

  const applyQuickFix = async (pipeline: Pipeline, patch: Record<string, unknown>, label: string) => {
    setBusyId(pipeline.id);
    setFeedback(null);
    try {
      await api.updatePipelineConfig(pipeline.id, patch);
      await onRefresh();
      setFeedback({
        kind: "info",
        text: `Updated ${pipeline.name} configuration (${label}). Run a simulated execution to verify recovery.`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to update pipeline configuration.",
      });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Pipelines</h1>
          <p className="page-subtitle">
            Monitor simulated ETL/ELT pipelines, inspect latest execution results, and test
            configuration fixes safely.
          </p>
        </div>
      </div>

      {feedback && (
        <div className={`alert alert-${feedback.kind === "error" ? "error" : feedback.kind === "success" ? "success" : "info"}`}>
          {feedback.text}
        </div>
      )}

      {sortedPipelines.length === 0 ? (
        <div className="card">
          <p style={{ margin: 0, color: "var(--text-muted)" }}>No pipelines found.</p>
        </div>
      ) : (
        <div className="grid-2">
          {sortedPipelines.map((p) => {
            const options = SCENARIO_OPTIONS[p.name] || [{ key: "healthy_run", label: "Healthy Run" }];
            const currentScenario = selectedScenarios[p.id] || options[0].key;
            const latestRun = latestRuns[p.id];
            const relatedIncidents = incidents.filter((i) => i.pipeline_name === p.name);
            const openCount = relatedIncidents.filter((i) => i.status !== "RESOLVED").length;
            const configRows = extractHumanConfigPairs(p.config_json);

            return (
              <div
                key={p.id}
                className="card"
                style={{
                  borderTop: `4px solid ${
                    p.status === "FAILED" ? "#dc2626" : p.status === "HEALTHY" ? "#16a34a" : "#94a3b8"
                  }`,
                }}
              >
                <div className="header-row" style={{ marginBottom: 8 }}>
                  <div>
                    <h3 className="card-title" style={{ margin: 0 }}>
                      {p.name}
                    </h3>
                    <span style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                      {p.pipeline_type} • {p.environment}
                    </span>
                  </div>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    {openCount > 0 && (
                      <span className="badge badge-red">{openCount} Open Issue</span>
                    )}
                    <StatusBadge value={p.status} />
                  </div>
                </div>

                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", margin: "0 0 12px" }}>
                  {p.description}
                </p>

                <div className="kv-grid" style={{ marginBottom: 14 }}>
                  <div className="kv-item">
                    <span className="kv-label">Data Flow</span>
                    <span className="kv-value">
                      {p.source_system} → {p.destination_system}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Latest Run</span>
                    <span className="kv-value">
                      {latestRun ? (
                        <>
                          <StatusBadge value={latestRun.status} />{" "}
                          <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                            {formatTimestamp(latestRun.finished_at)}
                          </span>
                          {latestRun.status === "SUCCESS" && (
                            <span style={{ fontSize: "0.82rem", color: "var(--success)", marginLeft: 6 }}>
                              ({latestRun.rows_processed.toLocaleString()} rows)
                            </span>
                          )}
                        </>
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>Not run yet</span>
                      )}
                    </span>
                  </div>
                </div>

                {latestRun?.error_message && (
                  <div className="alert alert-error" style={{ marginBottom: 12, fontSize: "0.84rem" }}>
                    <strong>Latest Error:</strong> {latestRun.error_message}
                  </div>
                )}

                <div className="section-block" style={{ marginBottom: 14 }}>
                  <div className="kv-label" style={{ marginBottom: 6 }}>
                    Active Configuration
                  </div>
                  <div className="kv-grid">
                    {configRows.map((row) => (
                      <div key={row.key} className="kv-item">
                        <span className="kv-label" style={{ fontSize: "0.72rem" }}>
                          {row.key}
                        </span>
                        <span className="kv-value" style={{ fontSize: "0.84rem" }}>
                          {row.value}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div style={{ marginBottom: 14 }}>
                  <div className="kv-label" style={{ marginBottom: 6 }}>
                    Associated Incidents ({relatedIncidents.length})
                  </div>
                  {relatedIncidents.length === 0 ? (
                    <span style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                      None recorded yet.
                    </span>
                  ) : (
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {relatedIncidents.slice(0, 5).map((inc) => (
                        <button
                          key={inc.id}
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onOpenIncident(inc.id)}
                          title={inc.title}
                        >
                          {inc.incident_code} ({inc.status === "RESOLVED" ? "Resolved" : "Open"})
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="form-stack">
                  <div>
                    <label className="field-label">Simulation Scenario</label>
                    <select
                      className="select"
                      value={currentScenario}
                      onChange={(e) =>
                        setSelectedScenarios((prev) => ({ ...prev, [p.id]: e.target.value }))
                      }
                    >
                      {options.map((opt) => (
                        <option key={opt.key} value={opt.key}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button
                      className="btn btn-primary"
                      disabled={busyId === p.id}
                      onClick={() => runSimulation(p)}
                    >
                      {busyId === p.id ? "Running Simulation…" : "Run Simulated Execution"}
                    </button>

                    {p.name === "customer_etl" && (
                      <button
                        className="btn btn-success"
                        disabled={busyId === p.id}
                        onClick={() =>
                          applyQuickFix(
                            p,
                            { column_mapping: { full_name: "customer_name", email: "email", tier: "tier" } },
                            "Map full_name → customer_name"
                          )
                        }
                      >
                        Apply Mapping Fix
                      </button>
                    )}

                    {p.name === "orders_etl" && (
                      <>
                        <button
                          className="btn btn-success"
                          disabled={busyId === p.id}
                          onClick={() =>
                            applyQuickFix(
                              p,
                              {
                                column_mapping: {
                                  total_amount_cents: "order_total_cents",
                                  order_status: "order_status",
                                },
                              },
                              "Map total_amount_cents → order_total_cents"
                            )
                          }
                        >
                          Apply Mapping Fix
                        </button>
                        <button
                          className="btn"
                          disabled={busyId === p.id}
                          onClick={() =>
                            applyQuickFix(
                              p,
                              { api_version: "v3", backoff_enabled: true },
                              "Enable API v3 + Backoff"
                            )
                          }
                        >
                          Enable API v3 + Backoff
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {lastRunLogs && (
        <div className="card">
          <div className="header-row" style={{ marginBottom: 10 }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              Latest Execution Logs — {lastRunLogs.pipelineName}
            </h3>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setLastRunLogs(null)}
            >
              Dismiss
            </button>
          </div>
          <LogViewer logs={lastRunLogs.logs} />
        </div>
      )}
    </div>
  );
}
