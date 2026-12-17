"""Typed Pydantic request and response contracts for PipelineMind AI."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import (
    AttemptResult,
    ConfidenceLevel,
    FailureCategory,
    FeedbackType,
    IncidentStatus,
    VerificationStatus,
)


class PipelineRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    pipeline_id: str
    status: str
    scenario_key: str | None = None
    error_message: str | None = None
    logs: str
    rows_processed: int
    is_synthetic: bool
    started_at: datetime
    finished_at: datetime


class PipelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    pipeline_type: str
    source_system: str
    destination_system: str
    environment: str
    status: str
    description: str
    config_json: dict[str, Any]
    simulated_state_json: dict[str, Any]
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class PipelineDetailOut(PipelineOut):
    runs: list[PipelineRunOut] = Field(default_factory=list)


class TriggerSimulationRequest(BaseModel):
    scenario_key: str | None = Field(
        default=None,
        description="Optional scenario override (e.g. customer_schema_mismatch, orders_schema_mismatch, orders_upstream_api_change, healthy_run)",
    )
    create_incident_on_failure: bool = Field(default=True)


class UpdatePipelineConfigRequest(BaseModel):
    config_patch: dict[str, Any] = Field(default_factory=dict)


class AttemptCreate(BaseModel):
    action: str = Field(..., min_length=2, max_length=240)
    reason: str = Field(default="")
    conditions: str = Field(default="")
    result: AttemptResult
    notes: str = Field(default="")
    retain_to_hindsight: bool = Field(default=True)

    @field_validator("action")
    @classmethod
    def _strip_action(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Action must be at least 2 non-whitespace characters.")
        return cleaned


class AttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    action: str
    reason: str
    conditions: str
    result: str
    notes: str
    retained_in_hindsight: bool
    created_at: datetime


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    memory_mode: str
    recall_mode: str
    provider_used: str
    proposed_action: str
    explanation: str
    confidence: str
    uncertainty_notes: str
    requires_human_approval: bool
    memory_status: str
    evidence_json: list[dict[str, Any]]
    failed_attempts_json: list[dict[str, Any]]
    successful_fixes_json: list[dict[str, Any]]
    hindsight_reflect_summary: str | None = None
    created_at: datetime


class FeedbackCreate(BaseModel):
    recommendation_id: str | None = None
    feedback_type: FeedbackType
    correction: str = Field(default="")
    actual_root_cause: str | None = None
    attempted_fix: str | None = None
    fix_worked: bool | None = None
    retain_in_hindsight: bool = Field(default=True)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    recommendation_id: str | None
    feedback_type: str
    correction: str
    actual_root_cause: str | None
    attempted_fix: str | None
    fix_worked: bool | None
    retained_in_hindsight: bool
    hindsight_operation_id: str | None
    created_at: datetime


class ResolutionCreate(BaseModel):
    confirmed_root_cause: str = Field(..., min_length=3)
    resolution_summary: str = Field(..., min_length=3)
    verification_status: VerificationStatus = Field(default=VerificationStatus.ENGINEER_VERIFIED)
    notes: str = Field(default="")
    retain_in_hindsight: bool = Field(default=True)

    @field_validator("confirmed_root_cause", "resolution_summary")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("Field must be at least 3 non-whitespace characters.")
        return cleaned


class IncidentCreate(BaseModel):
    pipeline_id: str | None = None
    pipeline_name: str = Field(..., min_length=2, max_length=120)
    source_system: str = Field(default="unknown")
    destination_system: str = Field(default="unknown")
    environment: str = Field(default="development")
    title: str = Field(..., min_length=3, max_length=240)
    description: str = Field(default="")
    error_message: str = Field(..., min_length=3)
    logs: str = Field(default="")
    pipeline_context_json: dict[str, Any] = Field(default_factory=dict)
    is_synthetic: bool = Field(default=True)

    @field_validator("pipeline_name", "title", "error_message")
    @classmethod
    def _strip_incident_fields(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class IncidentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_code: str
    pipeline_id: str | None
    pipeline_name: str
    source_system: str
    destination_system: str
    environment: str
    title: str
    detected_category: str
    classification_confidence: str
    status: str
    verification_status: str
    retained_in_hindsight: bool
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class IncidentDetailOut(IncidentSummaryOut):
    pipeline_run_id: str | None
    description: str
    error_message: str
    logs: str
    pipeline_context_json: dict[str, Any]
    classification_reason: str
    confirmed_root_cause: str | None
    resolution_summary: str | None
    hindsight_document_id: str | None
    attempts: list[AttemptOut] = Field(default_factory=list)
    recommendations: list[RecommendationOut] = Field(default_factory=list)
    feedback_records: list[FeedbackOut] = Field(default_factory=list)


class RecommendRequest(BaseModel):
    memory_mode: str = Field(default="ON", pattern="^(ON|OFF)$")
    use_reflection: bool = Field(default=True)


class MemoryComparisonOut(BaseModel):
    incident_id: str
    incident_code: str
    memory_off: RecommendationOut
    memory_on: RecommendationOut
    evidence_count_off: int
    evidence_count_on: int
    difference_summary: str


class MemoryOperationLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str | None
    operation: str
    bank_id: str
    status: str
    query_or_summary: str
    result_count: int
    details_json: dict[str, Any]
    error_message: str | None
    created_at: datetime


class BandWorkerStatusIn(BaseModel):
    status: str = Field(..., pattern="^(CONNECTING|CONNECTED|DISCONNECTED|ERROR)$")
    agent_name: str | None = None
    room_id: str | None = None
    room_subscribed: bool = False
    last_error: str | None = None


class BandWorkerStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    agent_name: str | None = None
    room_id: str | None = None
    room_subscribed: bool = False
    last_error: str | None = None
    updated_at: datetime | None = None


class MemoryStatusOut(BaseModel):
    configured: bool
    base_url: str
    bank_id: str
    llm_provider: str
    groq_configured: bool
    band_configured: bool
    band_worker: BandWorkerStatusOut | None = None
    recent_operations: list[MemoryOperationLogOut] = Field(default_factory=list)


class BandMessageIn(BaseModel):
    room_id: str = Field(default="pipelinemind-room")
    sender_name: str = Field(default="operator")
    sender_type: str = Field(default="human", pattern="^(human|agent|system)$")
    content: str = Field(..., min_length=1)
    incident_id: str | None = None


class BandMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    room_id: str
    incident_id: str | None
    sender_type: str
    sender_name: str
    content: str
    action_taken: str | None
    retained_in_hindsight: bool
    created_at: datetime


class DashboardStatsOut(BaseModel):
    total_pipelines: int
    total_incidents: int
    active_failures: int
    resolved_incidents: int
    verified_resolutions: int
    hindsight_retained_count: int
    memory_assisted_recommendations: int
    category_breakdown: dict[str, int]
    recent_activity: list[dict[str, Any]]
    is_synthetic_dataset: bool = True


class SimulationTriggerResultOut(BaseModel):
    pipeline: PipelineOut
    run: PipelineRunOut
    incident: IncidentDetailOut | None = None
