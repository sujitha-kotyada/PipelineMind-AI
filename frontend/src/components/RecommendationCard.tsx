import type { Recommendation } from "../types/api";
import {
  formatLabel,
  formatProvider,
  formatTimestamp,
  truncateId,
} from "../utils/formatters";
import { FormattedProse } from "./FormattedProse";
import { StatusBadge } from "./StatusBadge";

interface Props {
  rec: Recommendation;
  title?: string;
}

export function RecommendationCard({ rec, title }: Props) {
  return (
    <div
      className="card"
      style={{
        borderLeft: `4px solid ${rec.memory_mode === "ON" ? "#2563eb" : "#64748b"}`,
      }}
    >
      <div className="header-row" style={{ marginBottom: 14 }}>
        <div>
          <strong style={{ fontSize: "1.02rem" }}>
            {title || (rec.memory_mode === "ON" ? "Memory-Assisted Recommendation" : "Baseline Recommendation (Memory Off)")}
          </strong>
          <div style={{ fontSize: "0.82rem", color: "var(--text-muted)", marginTop: 2 }}>
            Engine: {formatProvider(rec.provider_used)} • Generated {formatTimestamp(rec.created_at)}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <StatusBadge value={rec.memory_status} />
          <StatusBadge value={rec.confidence} label={`Confidence: ${formatLabel(rec.confidence)}`} />
        </div>
      </div>

      <div className="form-stack">
        <div className="section-block" style={{ background: "#ffffff" }}>
          <div className="kv-label" style={{ marginBottom: 4 }}>
            Recommended Next Action
          </div>
          <FormattedProse text={rec.proposed_action} />
        </div>

        <div className="section-block">
          <div className="kv-label" style={{ marginBottom: 4 }}>
            Reasoning &amp; Context
          </div>
          <FormattedProse text={rec.explanation} />
        </div>

        {rec.hindsight_reflect_summary && (
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            <div className="kv-label" style={{ color: "#1e40af", marginBottom: 4 }}>
              Hindsight Memory Synthesis
            </div>
            <FormattedProse text={rec.hindsight_reflect_summary} />
          </div>
        )}

        {rec.uncertainty_notes && (
          <div className="alert alert-warning" style={{ marginBottom: 0 }}>
            <div className="kv-label" style={{ color: "#92400e", marginBottom: 4 }}>
              Uncertainty &amp; Safety Limitations
            </div>
            <FormattedProse text={rec.uncertainty_notes} />
          </div>
        )}

        {rec.evidence_json && rec.evidence_json.length > 0 && (
          <div>
            <div className="kv-label" style={{ marginBottom: 8 }}>
              Supporting Hindsight Evidence ({rec.evidence_json.length})
            </div>
            <ul className="evidence-list">
              {rec.evidence_json.slice(0, 6).map((ev, idx) => (
                <li key={ev.memory_id || idx} className="evidence-item">
                  <div className="header-row" style={{ marginBottom: 4 }}>
                    <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                      {ev.metadata?.incident_code && (
                        <strong>{ev.metadata.incident_code}</strong>
                      )}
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
                        ID: {truncateId(ev.memory_id)}
                      </span>
                    )}
                  </div>
                  <FormattedProse text={ev.text} />
                </li>
              ))}
            </ul>
            {rec.evidence_json.length > 6 && (
              <div className="field-hint" style={{ marginTop: 6 }}>
                Showing top 6 of {rec.evidence_json.length} recalled memory records.
              </div>
            )}
          </div>
        )}

        {rec.failed_attempts_json && rec.failed_attempts_json.length > 0 && (
          <div className="alert alert-error" style={{ marginBottom: 0 }}>
            <strong>Prior Failed Attempts Detected:</strong> {rec.failed_attempts_json.length}{" "}
            historical memory item(s) warned about actions that previously failed.
          </div>
        )}

        <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
          Human approval required before applying any pipeline changes:{" "}
          <strong>{rec.requires_human_approval ? "Yes" : "No"}</strong>
        </div>
      </div>
    </div>
  );
}
