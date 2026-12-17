import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { FormattedProse } from "../components/FormattedProse";
import { LogViewer } from "../components/LogViewer";
import { StatusBadge } from "../components/StatusBadge";
import type { IncidentDetail, IncidentSummary } from "../types/api";
import {
  cleanRawText,
  formatCategory,
  formatLabel,
  formatProvider,
  formatTimestamp,
  truncateId,
} from "../utils/formatters";

interface Props {
  incidents: IncidentSummary[];
  selectedIncident: IncidentDetail | null;
  onSelectIncident: (id: string) => Promise<void>;
  onRefresh: () => Promise<void>;
}

type ActionTab = "attempt" | "feedback" | "resolution";
type IncidentActionMode = "investigate_hindsight" | "baseline_off" | "save_lesson";

interface RetainResultState {
  incident_code: string;
  status: string;
  operation_id?: string | null;
  retained_in_hindsight?: boolean;
  error?: string | null;
}

export function IncidentsPage({ incidents, selectedIncident, onSelectIncident, onRefresh }: Props) {
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [selectedAction, setSelectedAction] = useState<IncidentActionMode>("investigate_hindsight");
  const [retainResults, setRetainResults] = useState<Record<string, RetainResultState>>({});
  const [actionTab, setActionTab] = useState<ActionTab>("attempt");
  const [busy, setBusy] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ kind: "info" | "error" | "success"; text: string } | null>(null);
  const activeIncidentIdRef = useRef<string | null>(selectedIncident?.id || null);

  // Create form state
  const [pipelineName, setPipelineName] = useState("customer_etl");
  const [title, setTitle] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [logs, setLogs] = useState("");

  // Attempt form state
  const [attAction, setAttAction] = useState("Restart pipeline");
  const [attReason, setAttReason] = useState("Check whether failure was transient");
  const [attResult, setAttResult] = useState("FAILED");
  const [attNotes, setAttNotes] = useState("");

  // Feedback form state
  const [fbType, setFbType] = useState("CORRECTION");
  const [fbCorrection, setFbCorrection] = useState("");
  const [fbRootCause, setFbRootCause] = useState("");

  // Resolution form state
  const [resRootCause, setResRootCause] = useState("");
  const [resSummary, setResSummary] = useState("");
  const [resVerify, setResVerify] = useState("ENGINEER_VERIFIED");

  useEffect(() => {
    const nextId = selectedIncident?.id || null;
    if (activeIncidentIdRef.current !== nextId) {
      activeIncidentIdRef.current = nextId;
      // Clear per-incident form drafts whenever switching to a different incident
      setAttNotes("");
      setFbCorrection("");
      setFbRootCause("");
      setResRootCause("");
      setResSummary("");
      setResVerify("ENGINEER_VERIFIED");
    }
  }, [selectedIncident?.id]);

  useEffect(() => {
    if (!selectedIncident && incidents.length > 0) {
      void onSelectIncident(incidents[0].id);
    }
  }, [incidents, selectedIncident, onSelectIncident]);

  const filtered = incidents.filter((i) => {
    if (statusFilter && i.status !== statusFilter) return false;
    if (categoryFilter && i.detected_category !== categoryFilter) return false;
    return true;
  });

  const categories = Array.from(new Set(incidents.map((i) => i.detected_category))).sort();
  const latestRec = selectedIncident?.recommendations[0] || null;
  const latestMemoryRec =
    selectedIncident?.recommendations.find((r) => r.memory_mode === "ON") || null;
  const latestBaselineRec =
    selectedIncident?.recommendations.find((r) => r.memory_mode === "OFF") || null;
  const currentRetainResult = selectedIncident ? retainResults[selectedIncident.id] || null : null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanPipeline = pipelineName.trim();
    const cleanTitle = title.trim();
    const cleanError = errorMessage.trim();
    if (cleanPipeline.length < 2 || cleanTitle.length < 3 || cleanError.length < 3) {
      setNotice({
        kind: "error",
        text: "Pipeline name, title (3+ chars), and error message (3+ chars) are required.",
      });
      return;
    }
    setBusy(true);
    setBusyAction("create");
    setNotice(null);
    try {
      const created = await api.createIncident({
        pipeline_name: cleanPipeline,
        source_system: "manual_entry",
        destination_system: "Analytics_Warehouse",
        environment: "development",
        title: cleanTitle,
        description: "Manually submitted synthetic incident",
        error_message: cleanError,
        logs,
      });
      setTitle("");
      setErrorMessage("");
      setLogs("");
      setShowCreate(false);
      await onRefresh();
      await onSelectIncident(created.id);
      setNotice({ kind: "success", text: `Created and classified ${created.incident_code}.` });
    } catch (err) {
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to create incident.",
      });
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const runRecommend = async (mode: "ON" | "OFF") => {
    if (!selectedIncident) return;
    const targetId = selectedIncident.id;
    setBusy(true);
    setBusyAction(mode === "ON" ? "investigate" : "baseline");
    setNotice(null);
    try {
      const rec = await api.recommend(targetId, mode, mode === "ON");
      if (activeIncidentIdRef.current !== targetId) return;
      await onSelectIncident(targetId);
      await onRefresh();
      if (activeIncidentIdRef.current !== targetId) return;
      setNotice({
        kind: "info",
        text: `Generated ${mode === "ON" ? "memory-assisted" : "baseline (Memory OFF)"} recommendation (${formatLabel(rec.memory_status)}).`,
      });
    } catch (err) {
      if (activeIncidentIdRef.current !== targetId) return;
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Recommendation request failed.",
      });
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const handleAttempt = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedIncident) return;
    const cleanAction = attAction.trim();
    if (cleanAction.length < 2) {
      setNotice({ kind: "error", text: "Enter a troubleshooting action (at least 2 characters)." });
      return;
    }
    const targetId = selectedIncident.id;
    setBusy(true);
    setBusyAction("attempt");
    setNotice(null);
    try {
      await api.recordAttempt(targetId, {
        action: cleanAction,
        reason: attReason.trim(),
        conditions: selectedIncident.environment,
        result: attResult,
        notes: attNotes.trim(),
      });
      if (activeIncidentIdRef.current !== targetId) return;
      setAttNotes("");
      await onSelectIncident(targetId);
      setNotice({ kind: "success", text: "Troubleshooting attempt recorded and sent to Hindsight." });
    } catch (err) {
      if (activeIncidentIdRef.current !== targetId) return;
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to record troubleshooting attempt.",
      });
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedIncident) return;
    const cleanCorrection = fbCorrection.trim();
    if (!cleanCorrection) {
      setNotice({ kind: "error", text: "Enter feedback or correction guidance before submitting." });
      return;
    }
    const targetId = selectedIncident.id;
    setBusy(true);
    setBusyAction("feedback");
    setNotice(null);
    try {
      await api.submitFeedback(targetId, {
        recommendation_id: latestRec?.id || null,
        feedback_type: fbType,
        correction: cleanCorrection,
        actual_root_cause: fbRootCause.trim() || undefined,
      });
      if (activeIncidentIdRef.current !== targetId) return;
      setFbCorrection("");
      setFbRootCause("");
      await onSelectIncident(targetId);
      setNotice({ kind: "success", text: "Engineer feedback saved and sent to Hindsight." });
    } catch (err) {
      if (activeIncidentIdRef.current !== targetId) return;
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to submit feedback.",
      });
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const handleResolution = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedIncident) return;
    const cleanRoot = resRootCause.trim();
    const cleanSummary = resSummary.trim();
    if (cleanRoot.length < 3 || cleanSummary.length < 3) {
      setNotice({
        kind: "error",
        text: "Confirmed root cause and fix summary must each be at least 3 characters.",
      });
      return;
    }
    const targetId = selectedIncident.id;
    setBusy(true);
    setBusyAction("resolution");
    setNotice(null);
    try {
      await api.recordResolution(targetId, {
        confirmed_root_cause: cleanRoot,
        resolution_summary: cleanSummary,
        verification_status: resVerify,
      });
      if (activeIncidentIdRef.current !== targetId) return;
      setResRootCause("");
      setResSummary("");
      await onSelectIncident(targetId);
      await onRefresh();
      setNotice({
        kind: resVerify === "UNVERIFIED" ? "info" : "success",
        text:
          resVerify === "UNVERIFIED"
            ? "Saved unverified notes. Incident stays Investigating until verified."
            : `Resolution marked ${formatLabel(resVerify)} and retained in Hindsight.`,
      });
    } catch (err) {
      if (activeIncidentIdRef.current !== targetId) return;
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to record resolution.",
      });
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Incidents &amp; Investigation</h1>
          <p className="page-subtitle">
            Review what failed, why it happened, what PipelineMind recalled from Hindsight, and
            verify the final fix before closing.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select
            className="select"
            style={{ width: 165 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="">All Statuses</option>
            <option value="OPEN">Open</option>
            <option value="INVESTIGATING">Investigating</option>
            <option value="RESOLVED">Resolved</option>
          </select>
          <select
            className="select"
            style={{ width: 195 }}
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by failure category"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {formatCategory(c)}
              </option>
            ))}
          </select>
          <button className="btn btn-primary" onClick={() => setShowCreate((v) => !v)}>
            {showCreate ? "Close Form" : "+ Report Incident"}
          </button>
        </div>
      </div>

      {notice && (
        <div className={`alert alert-${notice.kind === "error" ? "error" : notice.kind === "success" ? "success" : "info"}`}>
          {notice.text}
        </div>
      )}

      {showCreate && (
        <form className="card form-stack" style={{ marginBottom: 20 }} onSubmit={handleCreate}>
          <h3 className="card-title">Report a New Pipeline Incident</h3>
          <div className="grid-2" style={{ marginBottom: 0 }}>
            <div>
              <label className="field-label">Pipeline Name</label>
              <input
                className="input"
                placeholder="e.g. customer_etl"
                value={pipelineName}
                onChange={(e) => setPipelineName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="field-label">Incident Summary Title</label>
              <input
                className="input"
                placeholder="e.g. Source column missing during daily load"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </div>
          </div>
          <div>
            <label className="field-label">Error Message</label>
            <input
              className="input"
              placeholder="Paste the primary failure message"
              value={errorMessage}
              onChange={(e) => setErrorMessage(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="field-label">Execution Logs (Optional)</label>
            <textarea
              className="textarea"
              rows={3}
              placeholder="Paste relevant log lines..."
              value={logs}
              onChange={(e) => setLogs(e.target.value)}
            />
          </div>
          <div>
            <button className="btn btn-primary" disabled={busy} type="submit">
              Create &amp; Classify Incident
            </button>
          </div>
        </form>
      )}

      <div className="incidents-layout">
        <div className="card">
          <h3 className="card-title">Incident Queue ({filtered.length})</h3>
          <p className="card-description">Select an incident to view its investigation.</p>
          {filtered.length === 0 ? (
            <p style={{ color: "var(--text-muted)", margin: 0 }}>
              No matching incidents found. Trigger a simulation on the Pipelines page or click + Report Incident.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {filtered.map((inc) => {
                const active = selectedIncident?.id === inc.id;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    className={`queue-item ${active ? "active" : ""}`}
                    onClick={() => {
                      setNotice(null);
                      void onSelectIncident(inc.id);
                    }}
                  >
                    <div className="header-row">
                      <strong>
                        {inc.incident_code} • {inc.pipeline_name}
                      </strong>
                      <StatusBadge value={inc.status} />
                    </div>
                    <div style={{ fontSize: "0.88rem", color: "var(--text-secondary)" }}>
                      {inc.title}
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      <span className="badge badge-slate">{formatCategory(inc.detected_category)}</span>
                      <StatusBadge value={inc.verification_status} />
                      <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginLeft: "auto" }}>
                        {formatTimestamp(inc.created_at)}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div>
          {!selectedIncident ? (
            <div className="card">
              <p style={{ margin: 0, color: "var(--text-muted)" }}>
                Select an incident from the queue to start investigating.
              </p>
            </div>
          ) : (
            <div className="form-stack" style={{ gap: 18 }}>
              {/* Incident Header Summary */}
              <div className="card">
                <div className="header-row" style={{ marginBottom: 14 }}>
                  <div>
                    <h2 style={{ margin: 0, fontSize: "1.25rem" }}>
                      {selectedIncident.incident_code}: {selectedIncident.title}
                    </h2>
                    <div style={{ fontSize: "0.86rem", color: "var(--text-muted)", marginTop: 3 }}>
                      Reported {formatTimestamp(selectedIncident.created_at)} • Environment:{" "}
                      {selectedIncident.environment}
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <StatusBadge value={selectedIncident.status} />
                    <StatusBadge value={selectedIncident.verification_status} />
                  </div>
                </div>

                <div className="kv-grid" style={{ marginBottom: 16 }}>
                  <div className="kv-item">
                    <span className="kv-label">Pipeline</span>
                    <span className="kv-value">
                      <strong>{selectedIncident.pipeline_name}</strong>
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Failure Category</span>
                    <span className="kv-value">
                      {formatCategory(selectedIncident.detected_category)}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">AI Confidence</span>
                    <span className="kv-value">
                      {latestMemoryRec ? (
                        <StatusBadge
                          value={latestMemoryRec.confidence}
                          label={formatLabel(latestMemoryRec.confidence)}
                        />
                      ) : (
                        "Not investigated yet"
                      )}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Memory Retrieval</span>
                    <span className="kv-value">
                      {latestMemoryRec ? (
                        <StatusBadge value={latestMemoryRec.memory_status} />
                      ) : selectedIncident.retained_in_hindsight ? (
                        <StatusBadge value="RETAINED" label="Lesson Retained" />
                      ) : (
                        "Not queried yet"
                      )}
                    </span>
                  </div>
                </div>

                <div
                  role="tablist"
                  aria-label="Incident workflow actions"
                  style={{ display: "flex", gap: 8, flexWrap: "wrap" }}
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={selectedAction === "investigate_hindsight"}
                    className={selectedAction === "investigate_hindsight" ? "btn btn-primary" : "btn"}
                    onClick={() => {
                      setSelectedAction("investigate_hindsight");
                      if (!busy && !latestMemoryRec) {
                        void runRecommend("ON");
                      }
                    }}
                  >
                    Investigate with Hindsight
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={selectedAction === "baseline_off"}
                    className={selectedAction === "baseline_off" ? "btn btn-primary" : "btn"}
                    onClick={() => {
                      setSelectedAction("baseline_off");
                      if (!busy && !latestBaselineRec) {
                        void runRecommend("OFF");
                      }
                    }}
                  >
                    Run Baseline (Memory OFF)
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={selectedAction === "save_lesson"}
                    className={selectedAction === "save_lesson" ? "btn btn-primary" : "btn"}
                    onClick={() => setSelectedAction("save_lesson")}
                  >
                    Save Lesson to Hindsight
                  </button>
                </div>
              </div>

              {/* Action View 1: Investigate with Hindsight */}
              {selectedAction === "investigate_hindsight" && (
                <div className="card form-stack" style={{ gap: 16 }}>
                  <div className="header-row">
                    <div>
                      <h3 className="card-title" style={{ margin: 0 }}>
                        Investigate with Hindsight Memory
                      </h3>
                      <p className="card-description" style={{ margin: "2px 0 0" }}>
                        Analyzes the incident and recalls similar historical failures and verified fixes from Hindsight.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busy}
                      onClick={() => void runRecommend("ON")}
                    >
                      {busyAction === "investigate"
                        ? "Investigating…"
                        : latestMemoryRec
                          ? "Re-run Hindsight Investigation"
                          : "Run Hindsight Investigation"}
                    </button>
                  </div>

                  {/* A. What happened? */}
                  <div className="section-block">
                    <h3 className="section-block-title">
                      <span className="section-step">A</span> What happened?
                    </h3>
                    <p style={{ margin: "0 0 8px", fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                      Data flow: <strong>{selectedIncident.source_system}</strong> →{" "}
                      <strong>{selectedIncident.destination_system}</strong>
                    </p>
                    {selectedIncident.description && (
                      <p style={{ margin: "0 0 8px", fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                        {selectedIncident.description}
                      </p>
                    )}
                    <div className="alert alert-error" style={{ marginBottom: 10 }}>
                      <strong>Error Message:</strong> {cleanRawText(selectedIncident.error_message)}
                    </div>
                    <LogViewer logs={selectedIncident.logs} />
                  </div>

                  {/* B. Why did it happen? */}
                  <div className="section-block">
                    <h3 className="section-block-title">
                      <span className="section-step">B</span> Why did it happen?
                    </h3>
                    {selectedIncident.confirmed_root_cause ? (
                      <div className="alert alert-success" style={{ marginBottom: 10 }}>
                        <div className="kv-label" style={{ color: "var(--success)", marginBottom: 4 }}>
                          Confirmed Root Cause ({formatLabel(selectedIncident.verification_status)})
                        </div>
                        <FormattedProse text={selectedIncident.confirmed_root_cause} />
                        {selectedIncident.resolution_summary && (
                          <div style={{ marginTop: 8 }}>
                            <strong>Applied Fix:</strong>{" "}
                            {cleanRawText(selectedIncident.resolution_summary)}
                          </div>
                        )}
                      </div>
                    ) : (
                      <p style={{ margin: "0 0 8px", fontSize: "0.9rem", color: "var(--text-muted)" }}>
                        Root cause has not been confirmed by an engineer yet.
                      </p>
                    )}
                    <div style={{ fontSize: "0.88rem", color: "var(--text-secondary)" }}>
                      <strong>Automatic Pre-Classification:</strong>{" "}
                      {formatCategory(selectedIncident.detected_category)} (
                      {formatLabel(selectedIncident.classification_confidence)} confidence) —{" "}
                      {cleanRawText(selectedIncident.classification_reason)}
                    </div>
                  </div>

                  {/* C. What did PipelineMind remember? */}
                  <div className="section-block">
                    <h3 className="section-block-title">
                      <span className="section-step">C</span> What did PipelineMind remember?
                    </h3>
                    {!latestMemoryRec ? (
                      <p style={{ margin: 0, color: "var(--text-muted)" }}>
                        Click <strong>Run Hindsight Investigation</strong> above to recall similar historical incidents.
                      </p>
                    ) : (
                      <div className="form-stack">
                        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                          <StatusBadge value={latestMemoryRec.memory_status} />
                          <span style={{ fontSize: "0.88rem", color: "var(--text-secondary)" }}>
                            {latestMemoryRec.evidence_json.length} historical memory record(s) retrieved
                            {latestMemoryRec.failed_attempts_json.length > 0 &&
                              ` • ${latestMemoryRec.failed_attempts_json.length} failed-attempt warning(s)`}
                          </span>
                        </div>
                        {latestMemoryRec.hindsight_reflect_summary ? (
                          <div className="alert alert-info" style={{ marginBottom: 0 }}>
                            <div className="kv-label" style={{ color: "#1e40af", marginBottom: 4 }}>
                              Hindsight Synthesis
                            </div>
                            <FormattedProse text={latestMemoryRec.hindsight_reflect_summary} />
                          </div>
                        ) : (
                          <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-muted)" }}>
                            No consolidated memory synthesis was returned for this query.
                          </p>
                        )}
                      </div>
                    )}
                  </div>

                  {/* D. What does PipelineMind recommend? */}
                  <div className="section-block" style={{ background: "#ffffff" }}>
                    <h3 className="section-block-title">
                      <span className="section-step">D</span> What does PipelineMind recommend?
                    </h3>
                    {!latestMemoryRec ? (
                      <p style={{ margin: 0, color: "var(--text-muted)" }}>
                        No Hindsight-assisted recommendation generated yet. Click{" "}
                        <strong>Run Hindsight Investigation</strong> above.
                      </p>
                    ) : (
                      <div className="form-stack">
                        <div className="header-row">
                          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                            <StatusBadge
                              value={latestMemoryRec.confidence}
                              label={`Confidence: ${formatLabel(latestMemoryRec.confidence)}`}
                            />
                            <StatusBadge value={latestMemoryRec.memory_status} />
                          </div>
                          <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                            {formatProvider(latestMemoryRec.provider_used)} •{" "}
                            {formatTimestamp(latestMemoryRec.created_at)}
                          </span>
                        </div>

                        <div>
                          <div className="kv-label" style={{ marginBottom: 4 }}>
                            Recommended Next Action
                          </div>
                          <FormattedProse text={latestMemoryRec.proposed_action} />
                        </div>

                        <div>
                          <div className="kv-label" style={{ marginBottom: 4 }}>
                            Explanation
                          </div>
                          <FormattedProse text={latestMemoryRec.explanation} />
                        </div>

                        {latestMemoryRec.uncertainty_notes && (
                          <div className="alert alert-warning" style={{ marginBottom: 0 }}>
                            <div className="kv-label" style={{ color: "var(--warning)", marginBottom: 4 }}>
                              Uncertainty &amp; Conditions
                            </div>
                            <FormattedProse text={latestMemoryRec.uncertainty_notes} />
                          </div>
                        )}

                        <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                          Human engineer approval required before applying changes.
                        </div>
                      </div>
                    )}
                  </div>

                  {/* E. What evidence supports the recommendation? */}
                  <div className="section-block">
                    <h3 className="section-block-title">
                      <span className="section-step">E</span> What evidence supports the recommendation?
                    </h3>

                    {latestMemoryRec && latestMemoryRec.evidence_json.length > 0 ? (
                      <div style={{ marginBottom: 12 }}>
                        <div className="kv-label" style={{ marginBottom: 6 }}>
                          Recalled Historical Evidence ({latestMemoryRec.evidence_json.length})
                        </div>
                        <ul className="evidence-list">
                          {latestMemoryRec.evidence_json.slice(0, 6).map((ev, idx) => (
                            <li key={ev.memory_id || idx} className="evidence-item">
                              <div className="header-row" style={{ marginBottom: 4 }}>
                                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                                  {ev.metadata?.incident_code && <strong>{ev.metadata.incident_code}</strong>}
                                  {ev.metadata?.pipeline_name && (
                                    <span className="badge badge-slate">{ev.metadata.pipeline_name}</span>
                                  )}
                                  <span className="badge badge-blue">{ev.type || "experience"}</span>
                                </div>
                                {ev.memory_id && (
                                  <span
                                    style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}
                                    title={ev.memory_id}
                                  >
                                    Ref: {truncateId(ev.memory_id)}
                                  </span>
                                )}
                              </div>
                              <FormattedProse text={ev.text} />
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : (
                      <p style={{ margin: "0 0 10px", fontSize: "0.88rem", color: "var(--text-muted)" }}>
                        No historical Hindsight records attached to the latest Hindsight investigation.
                      </p>
                    )}

                    {selectedIncident.attempts.length > 0 && (
                      <div style={{ marginBottom: 12 }}>
                        <div className="kv-label" style={{ marginBottom: 6 }}>
                          Attempted Troubleshooting Actions ({selectedIncident.attempts.length})
                        </div>
                        <div className="table-wrap">
                          <table className="table">
                            <thead>
                              <tr>
                                <th>Action</th>
                                <th>Outcome</th>
                                <th>Notes</th>
                                <th>In Hindsight</th>
                              </tr>
                            </thead>
                            <tbody>
                              {selectedIncident.attempts.map((a) => (
                                <tr key={a.id}>
                                  <td>{a.action}</td>
                                  <td>
                                    <StatusBadge value={a.result} />
                                  </td>
                                  <td>{a.notes || "—"}</td>
                                  <td>{a.retained_in_hindsight ? "Yes" : "No"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {selectedIncident.feedback_records.length > 0 && (
                      <div>
                        <div className="kv-label" style={{ marginBottom: 6 }}>
                          Engineer Feedback &amp; Corrections ({selectedIncident.feedback_records.length})
                        </div>
                        <ul className="evidence-list">
                          {selectedIncident.feedback_records.map((fb) => (
                            <li key={fb.id} className="evidence-item">
                              <div className="header-row" style={{ marginBottom: 4 }}>
                                <StatusBadge value={fb.feedback_type} />
                                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                                  {formatTimestamp(fb.created_at)} •{" "}
                                  {fb.retained_in_hindsight ? "Retained in Hindsight" : "Local only"}
                                </span>
                              </div>
                              <FormattedProse text={fb.correction} />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Action View 2: Run Baseline (Memory OFF) */}
              {selectedAction === "baseline_off" && (
                <div className="card form-stack" style={{ gap: 16 }}>
                  <div className="header-row">
                    <div>
                      <h3 className="card-title" style={{ margin: 0 }}>
                        Baseline Analysis (Memory OFF)
                      </h3>
                      <p className="card-description" style={{ margin: "2px 0 0" }}>
                        Control baseline that analyzes only current logs and error text without querying Hindsight memory.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busy}
                      onClick={() => void runRecommend("OFF")}
                    >
                      {busyAction === "baseline"
                        ? "Running Baseline…"
                        : latestBaselineRec
                          ? "Re-run Baseline (Memory OFF)"
                          : "Run Baseline (Memory OFF)"}
                    </button>
                  </div>

                  <div className="alert alert-info" style={{ marginBottom: 0 }}>
                    <strong>Memory OFF Mode:</strong> Historical Hindsight retrieval is disabled for
                    this analysis. Use this baseline to see how the agent performs using only the
                    current incident symptoms.
                  </div>

                  {!latestBaselineRec ? (
                    <div className="section-block">
                      <p style={{ margin: 0, color: "var(--text-muted)" }}>
                        {busy
                          ? "Generating Memory OFF baseline recommendation…"
                          : "No Memory OFF baseline result yet for this incident. Click Run Baseline (Memory OFF) above."}
                      </p>
                    </div>
                  ) : (
                    <div className="form-stack">
                      <div className="kv-grid">
                        <div className="kv-item">
                          <span className="kv-label">Provider</span>
                          <span className="kv-value">{formatProvider(latestBaselineRec.provider_used)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Confidence</span>
                          <span className="kv-value">
                            <StatusBadge
                              value={latestBaselineRec.confidence}
                              label={formatLabel(latestBaselineRec.confidence)}
                            />
                          </span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Memory Status</span>
                          <span className="kv-value">
                            <StatusBadge value={latestBaselineRec.memory_status} />
                          </span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Retrieved Evidence</span>
                          <span className="kv-value">
                            {latestBaselineRec.evidence_json.length} records (Memory disabled)
                          </span>
                        </div>
                      </div>

                      <div className="section-block" style={{ background: "#ffffff" }}>
                        <div className="kv-label" style={{ marginBottom: 4 }}>
                          Baseline Recommended Action
                        </div>
                        <FormattedProse text={latestBaselineRec.proposed_action} />
                      </div>

                      <div className="section-block">
                        <div className="kv-label" style={{ marginBottom: 4 }}>
                          Baseline Reasoning
                        </div>
                        <FormattedProse text={latestBaselineRec.explanation} />
                      </div>

                      {latestBaselineRec.uncertainty_notes && (
                        <div className="alert alert-warning" style={{ marginBottom: 0 }}>
                          <div className="kv-label" style={{ color: "var(--warning)", marginBottom: 4 }}>
                            Uncertainty &amp; Limitations
                          </div>
                          <FormattedProse text={latestBaselineRec.uncertainty_notes} />
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Action View 3: Save Lesson to Hindsight */}
              {selectedAction === "save_lesson" && (
                <div className="card form-stack" style={{ gap: 16 }}>
                  <div className="header-row">
                    <div>
                      <h3 className="card-title" style={{ margin: 0 }}>
                        Save Lesson to Hindsight
                      </h3>
                      <p className="card-description" style={{ margin: "2px 0 0" }}>
                        Persist this incident&apos;s root cause, troubleshooting attempts, corrections, and verified outcome in Hindsight.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-success"
                      disabled={busy}
                      onClick={async () => {
                        const targetId = selectedIncident.id;
                        setBusy(true);
                        setBusyAction("save_lesson");
                        setNotice(null);
                        try {
                          const r = await api.retainIncident(targetId);
                          if (activeIncidentIdRef.current !== targetId) return;
                          setRetainResults((prev) => ({
                            ...prev,
                            [targetId]: r,
                          }));
                          await onSelectIncident(targetId);
                          await onRefresh();
                          setNotice({
                            kind: r.status === "SUCCESS" ? "success" : "error",
                            text:
                              r.status === "SUCCESS"
                                ? `Retained ${r.incident_code} lesson in Hindsight.`
                                : `Hindsight retention status: ${r.status}${r.error ? ` (${r.error})` : ""}`,
                          });
                        } catch (err) {
                          if (activeIncidentIdRef.current !== targetId) return;
                          const errMsg =
                            err instanceof Error ? err.message : "Failed to retain lesson in Hindsight.";
                          setRetainResults((prev) => ({
                            ...prev,
                            [targetId]: {
                              incident_code: selectedIncident.incident_code,
                              status: "ERROR",
                              retained_in_hindsight: selectedIncident.retained_in_hindsight,
                              error: errMsg,
                            },
                          }));
                          setNotice({ kind: "error", text: errMsg });
                        } finally {
                          setBusy(false);
                          setBusyAction(null);
                        }
                      }}
                    >
                      {busyAction === "save_lesson" ? "Saving Lesson…" : "Retain Lesson in Hindsight"}
                    </button>
                  </div>

                  <div className="kv-grid">
                    <div className="kv-item">
                      <span className="kv-label">Hindsight Retention State</span>
                      <span className="kv-value">
                        <StatusBadge
                          value={selectedIncident.retained_in_hindsight ? "RETAINED" : "UNVERIFIED"}
                          label={selectedIncident.retained_in_hindsight ? "Retained" : "Not Yet Retained"}
                        />
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">Verification Status</span>
                      <span className="kv-value">
                        <StatusBadge value={selectedIncident.verification_status} />
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">Attempts / Feedback Count</span>
                      <span className="kv-value">
                        {selectedIncident.attempts.length} attempt(s) •{" "}
                        {selectedIncident.feedback_records.length} feedback record(s)
                      </span>
                    </div>
                    <div className="kv-item">
                      <span className="kv-label">Hindsight Document ID</span>
                      <span className="kv-value">
                        <code>{selectedIncident.hindsight_document_id || "Pending retention"}</code>
                      </span>
                    </div>
                  </div>

                  <div className="section-block">
                    <div className="kv-label" style={{ marginBottom: 6 }}>
                      Lesson Content Prepared for Hindsight
                    </div>
                    {selectedIncident.confirmed_root_cause ? (
                      <div className="form-stack">
                        <div>
                          <strong>Confirmed Root Cause:</strong>{" "}
                          {cleanRawText(selectedIncident.confirmed_root_cause)}
                        </div>
                        {selectedIncident.resolution_summary && (
                          <div>
                            <strong>Verified Fix:</strong>{" "}
                            {cleanRawText(selectedIncident.resolution_summary)}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="alert alert-warning" style={{ marginBottom: 0 }}>
                        No confirmed root cause or verified fix is recorded yet. Use{" "}
                        <strong>Confirm Verified Fix</strong> below before saving a final verified
                        lesson, or retain current observations now.
                      </div>
                    )}
                  </div>

                  {selectedIncident.feedback_records.length > 0 && (
                    <div className="section-block">
                      <div className="kv-label" style={{ marginBottom: 6 }}>
                        Included Engineer Corrections ({selectedIncident.feedback_records.length})
                      </div>
                      <ul className="evidence-list">
                        {selectedIncident.feedback_records.map((fb) => (
                          <li key={fb.id} className="evidence-item">
                            <div className="header-row" style={{ marginBottom: 4 }}>
                              <StatusBadge value={fb.feedback_type} />
                              <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                                {formatTimestamp(fb.created_at)}
                              </span>
                            </div>
                            <FormattedProse text={fb.correction} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {currentRetainResult && (
                    <div
                      className={`alert ${
                        currentRetainResult.status === "SUCCESS" ? "alert-success" : "alert-error"
                      }`}
                      style={{ marginBottom: 0 }}
                    >
                      <strong>Last Retention Operation Result:</strong>{" "}
                      <StatusBadge value={currentRetainResult.status} />
                      {currentRetainResult.operation_id && (
                        <span style={{ marginLeft: 8 }}>
                          Operation ID: <code>{currentRetainResult.operation_id}</code>
                        </span>
                      )}
                      {currentRetainResult.error && (
                        <div style={{ marginTop: 6 }}>{currentRetainResult.error}</div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Engineer Actions Panel */}
              <div className="card">
                <h3 className="card-title">Engineer Actions</h3>
                <p className="card-description">
                  Log actions tried, correct AI reasoning, or confirm a verified fix to teach
                  PipelineMind.
                </p>

                <div className="tabs-row">
                  <button
                    type="button"
                    className={`tab-pill ${actionTab === "attempt" ? "active" : ""}`}
                    onClick={() => setActionTab("attempt")}
                  >
                    1. Record Attempt
                  </button>
                  <button
                    type="button"
                    className={`tab-pill ${actionTab === "feedback" ? "active" : ""}`}
                    onClick={() => setActionTab("feedback")}
                  >
                    2. Feedback / Correction
                  </button>
                  <button
                    type="button"
                    className={`tab-pill ${actionTab === "resolution" ? "active" : ""}`}
                    onClick={() => setActionTab("resolution")}
                  >
                    3. Confirm Verified Fix
                  </button>
                </div>

                {actionTab === "attempt" && (
                  <form className="form-stack" onSubmit={handleAttempt}>
                    <div className="grid-2" style={{ marginBottom: 0 }}>
                      <div>
                        <label className="field-label">Action Attempted</label>
                        <input
                          className="input"
                          value={attAction}
                          onChange={(e) => setAttAction(e.target.value)}
                          required
                        />
                      </div>
                      <div>
                        <label className="field-label">Result</label>
                        <select
                          className="select"
                          value={attResult}
                          onChange={(e) => setAttResult(e.target.value)}
                        >
                          <option value="FAILED">Failed</option>
                          <option value="SUCCESS">Succeeded</option>
                          <option value="PARTIAL">Partial</option>
                          <option value="INCONCLUSIVE">Inconclusive</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="field-label">Reason &amp; Observed Outcome Notes</label>
                      <input
                        className="input"
                        placeholder="What happened after trying this action?"
                        value={attNotes}
                        onChange={(e) => setAttNotes(e.target.value)}
                      />
                    </div>
                    <div>
                      <button className="btn btn-primary" disabled={busy} type="submit">
                        Record Attempt &amp; Retain
                      </button>
                    </div>
                  </form>
                )}

                {actionTab === "feedback" && (
                  <form className="form-stack" onSubmit={handleFeedback}>
                    <div>
                      <label className="field-label">Feedback Type</label>
                      <select
                        className="select"
                        value={fbType}
                        onChange={(e) => setFbType(e.target.value)}
                      >
                        <option value="CORRECTION">Correction (AI missed context)</option>
                        <option value="ACCEPT">Accept Recommendation</option>
                        <option value="REJECT">Reject Recommendation</option>
                        <option value="NEEDS_MORE_EVIDENCE">Needs More Evidence</option>
                      </select>
                    </div>
                    <div>
                      <label className="field-label">Correction or Guidance</label>
                      <textarea
                        className="textarea"
                        rows={2}
                        placeholder="Explain what the AI should remember next time..."
                        value={fbCorrection}
                        onChange={(e) => setFbCorrection(e.target.value)}
                        required
                      />
                    </div>
                    <div>
                      <label className="field-label">Actual Root Cause (Optional)</label>
                      <input
                        className="input"
                        placeholder="e.g. Source column renamed to full_name"
                        value={fbRootCause}
                        onChange={(e) => setFbRootCause(e.target.value)}
                      />
                    </div>
                    <div>
                      <button className="btn btn-primary" disabled={busy} type="submit">
                        Submit Feedback to Hindsight
                      </button>
                    </div>
                  </form>
                )}

                {actionTab === "resolution" && (
                  <form className="form-stack" onSubmit={handleResolution}>
                    <div>
                      <label className="field-label">Confirmed Root Cause</label>
                      <input
                        className="input"
                        placeholder="State the verified underlying cause"
                        value={resRootCause}
                        onChange={(e) => setResRootCause(e.target.value)}
                        required
                      />
                    </div>
                    <div>
                      <label className="field-label">Fix Applied &amp; Verification Notes</label>
                      <textarea
                        className="textarea"
                        rows={2}
                        placeholder="Describe what fixed the pipeline and how it was verified"
                        value={resSummary}
                        onChange={(e) => setResSummary(e.target.value)}
                        required
                      />
                    </div>
                    <div>
                      <label className="field-label">Verification Level</label>
                      <select
                        className="select"
                        value={resVerify}
                        onChange={(e) => setResVerify(e.target.value)}
                      >
                        <option value="ENGINEER_VERIFIED">Engineer Verified (Marks Resolved)</option>
                        <option value="SIMULATION_VERIFIED">Simulation Verified (Marks Resolved)</option>
                        <option value="UNVERIFIED">Unverified (Keeps Incident Open)</option>
                      </select>
                    </div>
                    <div>
                      <button className="btn btn-success" disabled={busy} type="submit">
                        Save &amp; Retain Verified Resolution
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
