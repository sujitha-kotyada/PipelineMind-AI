import { useState } from "react";
import { api } from "../api/client";
import { FormattedProse } from "../components/FormattedProse";
import { StatusBadge } from "../components/StatusBadge";
import type { BandMessage, IncidentSummary, MemoryStatus } from "../types/api";
import {
  cleanRawText,
  formatLabel,
  formatTimestamp,
  truncateId,
} from "../utils/formatters";

interface Props {
  memoryStatus: MemoryStatus | null;
  bandMessages: BandMessage[];
  incidents: IncidentSummary[];
  refreshing?: boolean;
  onSelectIncident: (id: string) => void;
  onRefresh: () => Promise<void>;
}

export function MemoryBandPage({
  memoryStatus,
  bandMessages,
  incidents,
  refreshing = false,
  onSelectIncident,
  onRefresh,
}: Props) {
  const [senderName, setSenderName] = useState("operator");
  const [incidentId, setIncidentId] = useState("");
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const ops = memoryStatus?.recent_operations || [];
  const retainOps = ops.filter((o) => o.operation === "RETAIN");
  const recallOps = ops.filter((o) => o.operation === "RECALL");
  const reflectOps = ops.filter((o) => o.operation === "REFLECT");
  const learnedLessons = incidents.filter((i) => i.retained_in_hindsight);

  const sendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = content.trim();
    if (!trimmed) {
      setSendError("Enter a message or Band command before sending.");
      return;
    }
    setBusy(true);
    setSendError(null);
    try {
      await api.sendBandMessage({
        sender_name: senderName.trim() || "operator",
        content: trimmed,
        incident_id: incidentId || undefined,
      });
      setContent("");
      await onRefresh();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Memory &amp; Band Collaboration</h1>
          <p className="page-subtitle">
            Monitor Hindsight long-term memory operations (Retain, Recall, Reflect) and collaborate
            with PipelineMind through Band AI rooms.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={refreshing}
          onClick={() => void onRefresh()}
        >
          {refreshing ? "Refreshing…" : "Refresh Status"}
        </button>
      </div>

      {/* SECTION 1: HINDSIGHT MEMORY */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="header-row" style={{ marginBottom: 8 }}>
          <div>
            <h2 className="card-title" style={{ margin: 0, fontSize: "1.18rem" }}>
              Hindsight Long-Term Memory
            </h2>
            <p className="card-description" style={{ margin: "4px 0 0" }}>
              Persistent incident experience store that retains verified outcomes, recalls similar
              failures, and synthesizes lessons across runs.
            </p>
          </div>
          <StatusBadge value={memoryStatus?.configured ? "CONFIGURED" : "UNAVAILABLE"} />
        </div>

        <div className="kv-grid" style={{ margin: "14px 0 16px" }}>
          <div className="kv-item">
            <span className="kv-label">Service Endpoint</span>
            <span className="kv-value">
              <code>{memoryStatus?.base_url || "—"}</code>
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Memory Bank</span>
            <span className="kv-value">
              <code>{memoryStatus?.bank_id || "—"}</code>
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Retain Operations</span>
            <span className="kv-value">
              {retainOps.length} recent ({retainOps.filter((o) => o.status === "SUCCESS").length}{" "}
              succeeded)
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Recall / Reflect</span>
            <span className="kv-value">
              {recallOps.length} recall • {reflectOps.length} reflect
            </span>
          </div>
        </div>

        <div className="grid-2" style={{ marginBottom: 0 }}>
          <div>
            <h3 className="card-title">Previously Learned Lessons ({learnedLessons.length})</h3>
            <p className="card-description">
              Resolved incidents whose root cause and fix have been stored in Hindsight.
            </p>
            {learnedLessons.length === 0 ? (
              <p style={{ color: "var(--text-muted)", margin: 0 }}>
                No verified lessons retained yet. Confirm a resolution on an incident to teach
                Hindsight.
              </p>
            ) : (
              <ul className="evidence-list">
                {learnedLessons.map((inc) => (
                  <li key={inc.id} className="evidence-item">
                    <div className="header-row" style={{ marginBottom: 4 }}>
                      <strong>
                        {inc.incident_code} • {inc.pipeline_name}
                      </strong>
                      <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                        <StatusBadge value={inc.verification_status} />
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onSelectIncident(inc.id)}
                        >
                          Open
                        </button>
                      </div>
                    </div>
                    <div style={{ fontSize: "0.88rem", color: "var(--text-secondary)" }}>
                      {inc.title}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3 className="card-title">Recent Hindsight Operations</h3>
            <p className="card-description">
              Live audit trace of Retain, Recall, and Reflect API calls.
            </p>
            {ops.length === 0 ? (
              <p style={{ color: "var(--text-muted)", margin: 0 }}>
                No Hindsight operations logged yet.
              </p>
            ) : (
              <div className="table-wrap" style={{ maxHeight: 320, overflowY: "auto" }}>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Operation</th>
                      <th>Status</th>
                      <th>Items</th>
                      <th>Summary</th>
                      <th>Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ops.map((op) => (
                      <tr key={op.id}>
                        <td>
                          <strong>{op.operation}</strong>
                        </td>
                        <td>
                          <StatusBadge value={op.status} />
                        </td>
                        <td>{op.result_count}</td>
                        <td style={{ fontSize: "0.84rem", maxWidth: 280 }}>
                          {op.error_message
                            ? cleanRawText(op.error_message)
                            : cleanRawText(op.query_or_summary).slice(0, 140)}
                        </td>
                        <td style={{ fontSize: "0.8rem", color: "var(--text-muted)", whiteSpace: "nowrap" }}>
                          {formatTimestamp(op.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* SECTION 2: BAND AI COLLABORATION */}
      <div className="card">
        <div className="header-row" style={{ marginBottom: 8 }}>
          <div>
            <h2 className="card-title" style={{ margin: 0, fontSize: "1.18rem" }}>
              Band AI Collaboration
            </h2>
            <p className="card-description" style={{ margin: "4px 0 0" }}>
              Real-time shared room where engineers ask PipelineMind to investigate incidents and
              submit verified corrections.
            </p>
          </div>
          <StatusBadge
            value={
              memoryStatus?.band_worker?.status ||
              (memoryStatus?.band_configured ? "DISCONNECTED" : "UNCONFIGURED")
            }
          />
        </div>

        <div className="kv-grid" style={{ margin: "14px 0 16px" }}>
          <div className="kv-item">
            <span className="kv-label">Agent Name</span>
            <span className="kv-value">
              {memoryStatus?.band_worker?.agent_name || "Not connected"}
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Connected Room</span>
            <span className="kv-value" title={memoryStatus?.band_worker?.room_id || ""}>
              <code>{truncateId(memoryStatus?.band_worker?.room_id, 12)}</code>
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Subscription Status</span>
            <span className="kv-value">
              {memoryStatus?.band_worker?.room_subscribed ? "Subscribed" : "Not subscribed"}
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Last Status Update</span>
            <span className="kv-value">
              {formatTimestamp(memoryStatus?.band_worker?.updated_at)}
            </span>
          </div>
        </div>

        {memoryStatus?.band_worker?.last_error && (
          <div className="alert alert-error">
            <strong>Band Worker Error:</strong> {memoryStatus.band_worker.last_error}
          </div>
        )}

        <div className="grid-3" style={{ marginBottom: 18 }}>
          <div className="section-block">
            <div className="kv-label" style={{ marginBottom: 4 }}>
              Investigate Command
            </div>
            <code>Investigate INC-001</code>
            <p style={{ margin: "8px 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              Runs a Memory ON investigation for the specified incident and posts the recommended
              action and cited evidence back to the room.
            </p>
          </div>
          <div className="section-block">
            <div className="kv-label" style={{ marginBottom: 4 }}>
              Correction Command
            </div>
            <code>correction: INC-001 &lt;details&gt;</code>
            <p style={{ margin: "8px 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              Saves an engineer&apos;s root-cause correction as structured feedback and retains it
              in Hindsight for future incidents.
            </p>
          </div>
          <div className="section-block">
            <div className="kv-label" style={{ marginBottom: 4 }}>
              Verify Command
            </div>
            <code>verify: INC-001 &lt;fix summary&gt;</code>
            <p style={{ margin: "8px 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              Marks the incident Engineer-Verified &amp; Resolved and stores the verified lesson in
              Hindsight.
            </p>
          </div>
        </div>

        <div className="grid-2" style={{ marginBottom: 0 }}>
          <div>
            <h3 className="card-title">Room Activity ({bandMessages.length})</h3>
            <div
              style={{
                border: "1px solid var(--border-subtle)",
                borderRadius: 10,
                padding: 12,
                maxHeight: 380,
                overflowY: "auto",
                background: "var(--bg-subtle)",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              {bandMessages.length === 0 ? (
                <p style={{ color: "var(--text-muted)", margin: 0 }}>
                  No room messages recorded yet. Send a command on the right or from Band Desktop.
                </p>
              ) : (
                bandMessages.map((m) => (
                  <div
                    key={m.id}
                    style={{
                      padding: 12,
                      borderRadius: 8,
                      background: m.sender_type === "agent" ? "#eff6ff" : "#ffffff",
                      border: "1px solid var(--border-subtle)",
                    }}
                  >
                    <div className="header-row" style={{ marginBottom: 6 }}>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                        <strong>{m.sender_name}</strong>
                        <span className="badge badge-slate">{formatLabel(m.sender_type)}</span>
                        {m.action_taken && <StatusBadge value={m.action_taken} />}
                        {m.retained_in_hindsight && <StatusBadge value="RETAINED" label="Retained" />}
                      </div>
                      <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                        {formatTimestamp(m.created_at)}
                      </span>
                    </div>
                    <FormattedProse text={m.content} />
                  </div>
                ))
              )}
            </div>
          </div>

          <form className="form-stack" onSubmit={sendMessage}>
            <h3 className="card-title" style={{ marginBottom: 0 }}>
              Send Message via Band Bridge
            </h3>
            <p className="card-description" style={{ marginBottom: 4 }}>
              Messages sent here follow the exact same backend &amp; Hindsight workflow as Band
              Desktop.
            </p>
            {sendError && <div className="alert alert-error">{sendError}</div>}
            <div>
              <label className="field-label">Operator Name</label>
              <input
                className="input"
                placeholder="Your name"
                value={senderName}
                onChange={(e) => setSenderName(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label">Target Incident</label>
              <select
                className="select"
                value={incidentId}
                onChange={(e) => setIncidentId(e.target.value)}
              >
                <option value="">Auto-detect from message or active room context</option>
                {incidents.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.incident_code} — {i.pipeline_name} ({i.title})
                  </option>
                ))}
              </select>
              <div className="field-hint">
                If omitted and room context is ambiguous, PipelineMind will ask you to clarify.
              </div>
            </div>
            <div>
              <label className="field-label">Message or Command</label>
              <textarea
                className="textarea"
                rows={3}
                placeholder="e.g. Investigate INC-001 or correction: INC-001 ..."
                value={content}
                onChange={(e) => {
                  setContent(e.target.value);
                  if (sendError) setSendError(null);
                }}
              />
            </div>
            <div>
              <button className="btn btn-primary" disabled={busy} type="submit">
                {busy ? "Sending…" : "Send Message"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
