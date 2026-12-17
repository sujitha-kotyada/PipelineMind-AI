import type {
  Attempt,
  BandMessage,
  DashboardStats,
  FeedbackRecord,
  IncidentDetail,
  IncidentSummary,
  MemoryComparison,
  MemoryStatus,
  Pipeline,
  PipelineRun,
  Recommendation,
} from "../types/api";

async function extractApiErrorMessage(res: Response): Promise<string> {
  const text = await res.text();
  if (!text) return `Request failed (${res.status})`;
  try {
    const parsed = JSON.parse(text) as {
      detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
    };
    if (typeof parsed.detail === "string") {
      return parsed.detail;
    }
    if (Array.isArray(parsed.detail)) {
      const msgs = parsed.detail
        .map((d) => {
          const field = Array.isArray(d.loc) ? d.loc.slice(-1)[0] : null;
          return field ? `${String(field)}: ${d.msg || "Invalid value"}` : d.msg || "Invalid input";
        })
        .filter(Boolean);
      if (msgs.length > 0) return msgs.join("; ");
    }
  } catch {
    // Plain text error body
  }
  return text;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    throw new Error(await extractApiErrorMessage(res));
  }
  return (await res.json()) as T;
}

export const api = {
  getDashboard: () => request<DashboardStats>("/api/dashboard"),
  getPipelines: () => request<Pipeline[]>("/api/pipelines"),
  getPipeline: (id: string) => request<Pipeline>(`/api/pipelines/${id}`),
  updatePipelineConfig: (id: string, config_patch: Record<string, unknown>) =>
    request<Pipeline>(`/api/pipelines/${id}/config`, {
      method: "PATCH",
      body: JSON.stringify({ config_patch }),
    }),
  simulatePipeline: (id: string, scenario_key?: string, create_incident_on_failure = true) =>
    request<{ pipeline: Pipeline; run: PipelineRun; incident: IncidentDetail | null }>(
      `/api/pipelines/${id}/simulate`,
      {
        method: "POST",
        body: JSON.stringify({ scenario_key: scenario_key || null, create_incident_on_failure }),
      }
    ),
  getIncidents: (params?: { status?: string; category?: string }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.category) q.set("category", params.category);
    const qs = q.toString();
    return request<IncidentSummary[]>(`/api/incidents${qs ? `?${qs}` : ""}`);
  },
  getIncident: (id: string) => request<IncidentDetail>(`/api/incidents/${id}`),
  createIncident: (body: {
    pipeline_name: string;
    source_system: string;
    destination_system: string;
    environment: string;
    title: string;
    description: string;
    error_message: string;
    logs: string;
  }) => request<IncidentDetail>("/api/incidents", { method: "POST", body: JSON.stringify(body) }),
  recommend: (id: string, memory_mode: "ON" | "OFF", use_reflection = true) =>
    request<Recommendation>(`/api/incidents/${id}/recommend`, {
      method: "POST",
      body: JSON.stringify({ memory_mode, use_reflection }),
    }),
  compareMemory: (id: string) =>
    request<MemoryComparison>(`/api/incidents/${id}/compare`, { method: "POST" }),
  recordAttempt: (
    id: string,
    body: { action: string; reason: string; conditions: string; result: string; notes: string }
  ) =>
    request<Attempt>(`/api/incidents/${id}/attempts`, {
      method: "POST",
      body: JSON.stringify({ ...body, retain_to_hindsight: true }),
    }),
  submitFeedback: (
    id: string,
    body: {
      recommendation_id?: string | null;
      feedback_type: string;
      correction: string;
      actual_root_cause?: string;
      attempted_fix?: string;
      fix_worked?: boolean;
    }
  ) =>
    request<FeedbackRecord>(`/api/incidents/${id}/feedback`, {
      method: "POST",
      body: JSON.stringify({ ...body, retain_in_hindsight: true }),
    }),
  recordResolution: (
    id: string,
    body: {
      confirmed_root_cause: string;
      resolution_summary: string;
      verification_status: string;
      notes?: string;
    }
  ) =>
    request<IncidentDetail>(`/api/incidents/${id}/resolution`, {
      method: "POST",
      body: JSON.stringify({ ...body, retain_in_hindsight: true }),
    }),
  retainIncident: (id: string) =>
    request<{
      incident_code: string;
      status: string;
      operation_id?: string | null;
      retained_in_hindsight?: boolean;
      error?: string | null;
    }>(`/api/incidents/${id}/retain`, { method: "POST" }),
  getMemoryStatus: () => request<MemoryStatus>("/api/memory/status"),
  getBandMessages: () => request<BandMessage[]>("/api/band/messages"),
  sendBandMessage: (body: { sender_name: string; content: string; incident_id?: string }) =>
    request<BandMessage[]>("/api/band/messages", {
      method: "POST",
      body: JSON.stringify({
        room_id: "pipelinemind-room",
        sender_type: "human",
        ...body,
      }),
    }),
};
