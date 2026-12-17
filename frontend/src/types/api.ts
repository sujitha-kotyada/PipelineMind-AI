export interface PipelineRun {
  id: string;
  pipeline_id: string;
  status: string;
  scenario_key: string | null;
  error_message: string | null;
  logs: string;
  rows_processed: number;
  is_synthetic: boolean;
  started_at: string;
  finished_at: string;
}

export interface Pipeline {
  id: string;
  name: string;
  pipeline_type: string;
  source_system: string;
  destination_system: string;
  environment: string;
  status: string;
  description: string;
  config_json: Record<string, unknown>;
  simulated_state_json: Record<string, unknown>;
  is_synthetic: boolean;
  created_at: string;
  updated_at: string;
  runs?: PipelineRun[];
}

export interface Attempt {
  id: string;
  incident_id: string;
  action: string;
  reason: string;
  conditions: string;
  result: string;
  notes: string;
  retained_in_hindsight: boolean;
  created_at: string;
}

export interface MemoryEvidenceItem {
  memory_id?: string;
  type?: string;
  text: string;
  context?: string | null;
  tags?: string[];
  metadata?: Record<string, string>;
  occurred_start?: string | null;
  mentioned_at?: string | null;
  document_id?: string | null;
}

export interface Recommendation {
  id: string;
  incident_id: string;
  memory_mode: "ON" | "OFF";
  recall_mode: string;
  provider_used: string;
  proposed_action: string;
  explanation: string;
  confidence: "LOW" | "MEDIUM" | "HIGH";
  uncertainty_notes: string;
  requires_human_approval: boolean;
  memory_status: string;
  evidence_json: MemoryEvidenceItem[];
  failed_attempts_json: MemoryEvidenceItem[];
  successful_fixes_json: MemoryEvidenceItem[];
  hindsight_reflect_summary: string | null;
  created_at: string;
}

export interface FeedbackRecord {
  id: string;
  incident_id: string;
  recommendation_id: string | null;
  feedback_type: string;
  correction: string;
  actual_root_cause: string | null;
  attempted_fix: string | null;
  fix_worked: boolean | null;
  retained_in_hindsight: boolean;
  hindsight_operation_id: string | null;
  created_at: string;
}

export interface IncidentSummary {
  id: string;
  incident_code: string;
  pipeline_id: string | null;
  pipeline_name: string;
  source_system: string;
  destination_system: string;
  environment: string;
  title: string;
  detected_category: string;
  classification_confidence: string;
  status: string;
  verification_status: string;
  retained_in_hindsight: boolean;
  is_synthetic: boolean;
  created_at: string;
  updated_at: string;
}

export interface IncidentDetail extends IncidentSummary {
  pipeline_run_id: string | null;
  description: string;
  error_message: string;
  logs: string;
  pipeline_context_json: Record<string, unknown>;
  classification_reason: string;
  confirmed_root_cause: string | null;
  resolution_summary: string | null;
  hindsight_document_id: string | null;
  attempts: Attempt[];
  recommendations: Recommendation[];
  feedback_records: FeedbackRecord[];
}

export interface MemoryComparison {
  incident_id: string;
  incident_code: string;
  memory_off: Recommendation;
  memory_on: Recommendation;
  evidence_count_off: number;
  evidence_count_on: number;
  difference_summary: string;
}

export interface MemoryOperationLog {
  id: string;
  incident_id: string | null;
  operation: string;
  bank_id: string;
  status: string;
  query_or_summary: string;
  result_count: number;
  details_json: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
}

export interface BandWorkerStatus {
  status: string;
  agent_name: string | null;
  room_id: string | null;
  room_subscribed: boolean;
  last_error: string | null;
  updated_at: string | null;
}

export interface MemoryStatus {
  configured: boolean;
  base_url: string;
  bank_id: string;
  llm_provider: string;
  groq_configured: boolean;
  band_configured: boolean;
  band_worker?: BandWorkerStatus | null;
  recent_operations: MemoryOperationLog[];
}

export interface BandMessage {
  id: string;
  room_id: string;
  incident_id: string | null;
  sender_type: "human" | "agent" | "system";
  sender_name: string;
  content: string;
  action_taken: string | null;
  retained_in_hindsight: boolean;
  created_at: string;
}

export interface DashboardStats {
  total_pipelines: number;
  total_incidents: number;
  active_failures: number;
  resolved_incidents: number;
  verified_resolutions: number;
  hindsight_retained_count: number;
  memory_assisted_recommendations: number;
  category_breakdown: Record<string, number>;
  recent_activity: Array<{
    incident_id: string;
    incident_code: string;
    pipeline_name: string;
    title: string;
    detected_category: string;
    status: string;
    verification_status: string;
    retained_in_hindsight: boolean;
    created_at: string;
  }>;
  is_synthetic_dataset: boolean;
}
