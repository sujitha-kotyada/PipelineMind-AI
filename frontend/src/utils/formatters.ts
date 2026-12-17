/** Utilities for turning raw backend / LLM strings into clean, readable UI data. */

export function cleanRawText(raw: string | null | undefined): string {
  if (!raw) return "";
  let text = String(raw).trim();

  // Strip wrapping triple quotes if an LLM or serializer emitted them
  if (
    (text.startsWith('"""') && text.endsWith('"""')) ||
    (text.startsWith("'''") && text.endsWith("'''"))
  ) {
    text = text.slice(3, -3).trim();
  }

  // Unescape literal newline/tab sequences
  text = text.replace(/\\r\\n/g, "\n").replace(/\\n/g, "\n").replace(/\\t/g, "  ");

  // Convert Python-style serialized list strings ['a', 'b'] into clean bullet lines
  if (text.startsWith("[") && text.endsWith("]")) {
    const inner = text.slice(1, -1).trim();
    const quotedItems = inner.match(/(['"])((?:\\.|(?!\1).)*)\1/g);
    if (quotedItems && quotedItems.length > 0) {
      return quotedItems
        .map((item) => `- ${item.slice(1, -1).replace(/\\(['"])/g, "$1").trim()}`)
        .join("\n");
    }
  }

  return text;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  // Backend stores UTC; SQLite returns naive ISO strings without 'Z' or offset.
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso);
  const normalized = hasTz ? iso : `${iso}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function truncateId(value: string | null | undefined, keep = 8): string {
  if (!value) return "—";
  if (value.length <= keep + 4) return value;
  return `${value.slice(0, keep)}…`;
}

const CATEGORY_LABELS: Record<string, string> = {
  SCHEMA_MISMATCH: "Schema Mismatch",
  MISSING_DATA: "Missing Source Data",
  DATABASE_CONNECTION: "Database Connection",
  API_FAILURE: "API / Rate-Limit Failure",
  PERMISSION_ERROR: "Permission / Auth Failure",
  TRANSFORMATION_ERROR: "Transformation / SQL Error",
  RESOURCE_TIMEOUT: "Resource / Timeout",
  DEPENDENCY_FAILURE: "Upstream Dependency",
  UNKNOWN: "Unknown / Needs Evidence",
};

export function formatCategory(cat: string): string {
  return CATEGORY_LABELS[cat] || cat.replace(/_/g, " ");
}

const STATUS_LABELS: Record<string, string> = {
  OPEN: "Open",
  INVESTIGATING: "Investigating",
  RESOLVED: "Resolved",
  HEALTHY: "Healthy",
  IDLE: "Idle",
  FAILED: "Failed",
  SUCCESS: "Succeeded",
  PARTIAL: "Partial",
  INCONCLUSIVE: "Inconclusive",
  UNVERIFIED: "Unverified",
  SIMULATION_VERIFIED: "Simulation Verified",
  ENGINEER_VERIFIED: "Engineer Verified",
  RETRIEVED: "Memory Retrieved",
  NO_MATCH: "No Prior Match",
  NOT_QUERIED: "Memory Off",
  UNAVAILABLE: "Unavailable",
  ERROR: "Error",
  CONNECTED: "Connected",
  CONNECTING: "Connecting",
  DISCONNECTED: "Disconnected",
  CONFIGURED: "Connected",
  UNCONFIGURED: "Not Configured",
  HIGH: "High",
  MEDIUM: "Medium",
  LOW: "Low",
  INVESTIGATED_INCIDENT: "Investigated",
  POSTED_RECOMMENDATION: "Recommendation Posted",
  RECORDED_CORRECTION: "Correction Recorded",
  CORRECTION_PROCESSED: "Correction Saved",
  VERIFIED_RESOLUTION: "Verified",
  RESOLUTION_VERIFIED: "Verified & Resolved",
  CLARIFICATION_REQUESTED: "Clarification Requested",
  AUDIT_RECONCILIATION: "Audit Reconciliation",
};

export function formatLabel(value: string | null | undefined): string {
  if (!value) return "—";
  return STATUS_LABELS[value] || value.replace(/_/g, " ");
}

export function formatProvider(provider: string): string {
  if (provider.startsWith("groq:")) {
    return `Groq (${provider.slice(5)})`;
  }
  if (provider === "deterministic_fallback") {
    return "Deterministic Rule Engine";
  }
  return provider;
}

export function extractHumanConfigPairs(config: Record<string, unknown>): Array<{ key: string; value: string }> {
  const rows: Array<{ key: string; value: string }> = [];
  for (const [k, v] of Object.entries(config || {})) {
    const label = k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    if (k === "column_mapping" && v && typeof v === "object" && !Array.isArray(v)) {
      const pairs = Object.entries(v as Record<string, unknown>)
        .map(([src, tgt]) => `${src} → ${String(tgt)}`)
        .join(", ");
      rows.push({ key: "Column Mapping", value: pairs || "None" });
    } else if (v && typeof v === "object" && !Array.isArray(v)) {
      const nested = Object.entries(v as Record<string, unknown>)
        .map(([nk, nv]) => `${nk}: ${String(nv)}`)
        .join(", ");
      rows.push({ key: label, value: nested });
    } else {
      rows.push({ key: label, value: String(v) });
    }
  }
  return rows;
}
