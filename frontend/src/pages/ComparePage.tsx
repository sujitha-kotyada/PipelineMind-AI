import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { FormattedProse } from "../components/FormattedProse";
import { RecommendationCard } from "../components/RecommendationCard";
import type { IncidentSummary, MemoryComparison } from "../types/api";
import { formatCategory, formatLabel } from "../utils/formatters";

interface Props {
  incidents: IncidentSummary[];
}

export function ComparePage({ incidents }: Props) {
  const [selectedId, setSelectedId] = useState<string>("");
  const [comparison, setComparison] = useState<MemoryComparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const compareReqRef = useRef(0);

  useEffect(() => {
    if (incidents.length === 0) {
      setSelectedId("");
      setComparison(null);
      return;
    }
    const stillValid = incidents.some((i) => i.id === selectedId);
    if (!selectedId || !stillValid) {
      setSelectedId(incidents[0].id);
      setComparison(null);
      setError(null);
    }
  }, [incidents, selectedId]);

  const handleSelectChange = (nextId: string) => {
    compareReqRef.current += 1; // Invalidate any in-flight comparison for previous incident
    setSelectedId(nextId);
    setComparison(null);
    setError(null);
    setBusy(false);
  };

  const runComparison = async () => {
    const targetId = selectedId || incidents[0]?.id;
    if (!targetId) return;
    const reqId = ++compareReqRef.current;
    setBusy(true);
    setError(null);
    try {
      const res = await api.compareMemory(targetId);
      if (reqId !== compareReqRef.current) return;
      setComparison(res);
    } catch (err) {
      if (reqId !== compareReqRef.current) return;
      setComparison(null);
      setError(err instanceof Error ? err.message : "Comparison failed");
    } finally {
      if (reqId === compareReqRef.current) {
        setBusy(false);
      }
    }
  };

  const activeId = selectedId || incidents[0]?.id || "";
  const selectedIncident = incidents.find((i) => i.id === activeId);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Memory OFF vs. Memory ON Comparison</h1>
          <p className="page-subtitle">
            Run the exact same incident without historical memory and with Hindsight recall &amp;
            reflection to inspect how past experience changes the recommendation.
          </p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
          <div style={{ flex: "1 1 340px", maxWidth: 520 }}>
            <label className="field-label">Select Incident to Evaluate</label>
            <select
              className="select"
              value={activeId}
              onChange={(e) => handleSelectChange(e.target.value)}
            >
              {incidents.length === 0 ? (
                <option value="">No incidents available yet</option>
              ) : (
                incidents.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.incident_code} — {i.pipeline_name}: {i.title} ({formatCategory(i.detected_category)})
                  </option>
                ))
              )}
            </select>
          </div>
          <button
            className="btn btn-primary"
            disabled={busy || incidents.length === 0}
            onClick={() => void runComparison()}
          >
            {busy ? "Running Both Modes…" : "Compare Memory OFF vs. ON"}
          </button>
        </div>
        {selectedIncident && (
          <div style={{ marginTop: 10, fontSize: "0.86rem", color: "var(--text-muted)" }}>
            Selected: <strong>{selectedIncident.incident_code}</strong> ({selectedIncident.pipeline_name}) •{" "}
            Category: {formatCategory(selectedIncident.detected_category)} • Status:{" "}
            {formatLabel(selectedIncident.status)}
          </div>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {busy && (
        <div className="card" style={{ marginBottom: 20 }}>
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            Running Memory OFF baseline and Memory ON Hindsight comparison for{" "}
            <strong>{selectedIncident?.incident_code}</strong>…
          </p>
        </div>
      )}

      {!comparison && !busy && (
        <div className="card">
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            Choose an incident above (for example, an <code>orders_etl</code> incident after{" "}
            <code>customer_etl</code> has been resolved) and click{" "}
            <strong>Compare Memory OFF vs. ON</strong> to inspect side-by-side results.
          </p>
        </div>
      )}

      {comparison && !busy && (
        <div className="form-stack" style={{ gap: 20 }}>
          {/* Observed Difference Summary */}
          <div className="card" style={{ borderLeft: "4px solid var(--accent)" }}>
            <div className="header-row" style={{ marginBottom: 10 }}>
              <h3 className="card-title" style={{ margin: 0 }}>
                Observed Difference — {comparison.incident_code}
              </h3>
              <div style={{ display: "flex", gap: 8 }}>
                <span className="badge badge-slate">
                  Memory OFF Evidence: {comparison.evidence_count_off}
                </span>
                <span className="badge badge-blue">
                  Memory ON Evidence: {comparison.evidence_count_on}
                </span>
              </div>
            </div>
            <FormattedProse text={comparison.difference_summary} />

            {comparison.memory_on.memory_status === "RETRIEVED" && (
              <div className="alert alert-info" style={{ marginTop: 12, marginBottom: 0 }}>
                <strong>Why the Memory-Enabled Answer Is More Informed:</strong>
                <ul style={{ margin: "6px 0 0", paddingLeft: 20 }}>
                  <li>
                    Retrieved <strong>{comparison.evidence_count_on}</strong> historical Hindsight
                    memory record(s) instead of relying solely on current error logs.
                  </li>
                  {comparison.memory_on.failed_attempts_json.length > 0 && (
                    <li>
                      Identified{" "}
                      <strong>{comparison.memory_on.failed_attempts_json.length}</strong> prior
                      failed-attempt record(s) so the engineer can avoid repeating ineffective
                      restarts.
                    </li>
                  )}
                  {comparison.memory_on.successful_fixes_json.length > 0 && (
                    <li>
                      Surfaced{" "}
                      <strong>{comparison.memory_on.successful_fixes_json.length}</strong> prior
                      verified fix reference(s) with originating conditions.
                    </li>
                  )}
                  {comparison.memory_on.hindsight_reflect_summary && (
                    <li>
                      Included a consolidated Hindsight reflection synthesis connecting past
                      incidents to this failure.
                    </li>
                  )}
                </ul>
              </div>
            )}
          </div>

          {/* Side-by-Side Comparison */}
          <div className="grid-2">
            <RecommendationCard
              rec={comparison.memory_off}
              title="Without Memory (Memory OFF — Current Logs Only)"
            />
            <RecommendationCard
              rec={comparison.memory_on}
              title="With Memory (Memory ON — Hindsight Recall & Reflect)"
            />
          </div>
        </div>
      )}
    </div>
  );
}
