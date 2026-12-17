"""SQLAlchemy ORM models for PipelineMind AI."""

from datetime import datetime, timezone
from enum import StrEnum
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    """Generate string UUID primary key."""
    return str(uuid.uuid4())


class FailureCategory(StrEnum):
    """Unified 9-category ETL/ELT failure classification enum."""

    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
    MISSING_DATA = "MISSING_DATA"
    DATABASE_CONNECTION = "DATABASE_CONNECTION"
    API_FAILURE = "API_FAILURE"
    PERMISSION_ERROR = "PERMISSION_ERROR"
    TRANSFORMATION_ERROR = "TRANSFORMATION_ERROR"
    RESOURCE_TIMEOUT = "RESOURCE_TIMEOUT"
    DEPENDENCY_FAILURE = "DEPENDENCY_FAILURE"
    UNKNOWN = "UNKNOWN"


class IncidentStatus(StrEnum):
    """Lifecycle state of a pipeline incident."""

    OPEN = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    RESOLVED = "RESOLVED"


class VerificationStatus(StrEnum):
    """Distinguishes unverified ideas from verified resolutions."""

    UNVERIFIED = "UNVERIFIED"
    SIMULATION_VERIFIED = "SIMULATION_VERIFIED"
    ENGINEER_VERIFIED = "ENGINEER_VERIFIED"


class AttemptResult(StrEnum):
    """Outcome of a single troubleshooting action."""

    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"
    INCONCLUSIVE = "INCONCLUSIVE"


class ConfidenceLevel(StrEnum):
    """Evidence-strength indicator (never a certainty guarantee)."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class FeedbackType(StrEnum):
    """Engineer feedback classifications on AI recommendations."""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    CORRECTION = "CORRECTION"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


class Pipeline(Base):
    """Simulated ETL/ELT pipeline definition and current mutable config state."""

    __tablename__ = "pipelines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    pipeline_type: Mapped[str] = mapped_column(String(40), nullable=False, default="ETL")
    source_system: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_system: Mapped[str] = mapped_column(String(120), nullable=False)
    environment: Mapped[str] = mapped_column(String(40), nullable=False, default="development")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="IDLE")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    config_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    simulated_state_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    runs: Mapped[list["PipelineRun"]] = relationship(
        back_populates="pipeline", cascade="all, delete-orphan"
    )
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="pipeline", cascade="all, delete-orphan"
    )


class PipelineRun(Base):
    """Execution history record for a simulated pipeline run."""

    __tablename__ = "pipeline_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    pipeline_id: Mapped[str] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # SUCCESS | FAILED
    scenario_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    logs: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rows_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    pipeline: Mapped["Pipeline"] = relationship(back_populates="runs")


class Incident(Base):
    """Structured pipeline failure incident and verified resolution record."""

    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    pipeline_id: Mapped[str | None] = mapped_column(
        ForeignKey("pipelines.id", ondelete="SET NULL"), nullable=True, index=True
    )
    pipeline_name: Mapped[str] = mapped_column(String(120), nullable=False)
    pipeline_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_system: Mapped[str] = mapped_column(String(120), nullable=False, default="unknown")
    destination_system: Mapped[str] = mapped_column(String(120), nullable=False, default="unknown")
    environment: Mapped[str] = mapped_column(String(40), nullable=False, default="development")

    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    logs: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pipeline_context_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Classification (distinct from confirmed root cause)
    detected_category: Mapped[str] = mapped_column(
        String(50), nullable=False, default=FailureCategory.UNKNOWN.value
    )
    classification_confidence: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ConfidenceLevel.LOW.value
    )
    classification_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Status & Engineer-confirmed outcome
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=IncidentStatus.OPEN.value
    )
    confirmed_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=VerificationStatus.UNVERIFIED.value
    )
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hindsight_document_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    pipeline: Mapped["Pipeline | None"] = relationship(back_populates="incidents")
    attempts: Mapped[list["TroubleshootingAttempt"]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="TroubleshootingAttempt.created_at",
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="Recommendation.created_at.desc()",
    )
    feedback_records: Mapped[list["FeedbackRecord"]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="FeedbackRecord.created_at.desc()",
    )


class TroubleshootingAttempt(Base):
    """Individual troubleshooting step tried by an engineer and its outcome."""

    __tablename__ = "troubleshooting_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(240), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    conditions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    result: Mapped[str] = mapped_column(String(30), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped["Incident"] = relationship(back_populates="attempts")


class Recommendation(Base):
    """AI-generated troubleshooting recommendation (distinct from verified fix)."""

    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    memory_mode: Mapped[str] = mapped_column(String(10), nullable=False)  # ON | OFF
    recall_mode: Mapped[str] = mapped_column(
        String(30), nullable=False, default="recall"
    )  # none | recall | recall_reflect
    provider_used: Mapped[str] = mapped_column(String(80), nullable=False)
    proposed_action: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    uncertainty_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    memory_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="NOT_QUERIED"
    )  # NOT_QUERIED | RETRIEVED | NO_MATCH | UNAVAILABLE | ERROR
    evidence_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failed_attempts_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    successful_fixes_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    hindsight_reflect_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped["Incident"] = relationship(back_populates="recommendations")


class FeedbackRecord(Base):
    """Engineer feedback, corrections, and verification outcomes."""

    __tablename__ = "feedback_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recommendation_id: Mapped[str | None] = mapped_column(
        ForeignKey("recommendations.id", ondelete="SET NULL"), nullable=True
    )
    feedback_type: Mapped[str] = mapped_column(String(40), nullable=False)
    correction: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actual_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempted_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    fix_worked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hindsight_operation_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped["Incident"] = relationship(back_populates="feedback_records")


class MemoryOperationLog(Base):
    """Observable trace of actual Hindsight retain/recall/reflect calls."""

    __tablename__ = "memory_operation_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)  # RETAIN | RECALL | REFLECT
    bank_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # SUCCESS | UNAVAILABLE | ERROR
    query_or_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BandMessageLog(Base):
    """Shared room collaboration messages from Band AI and operators."""

    __tablename__ = "band_message_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    room_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default")
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    sender_type: Mapped[str] = mapped_column(String(20), nullable=False)  # human | agent | system
    sender_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str | None] = mapped_column(String(120), nullable=True)
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BandWorkerStatus(Base):
    """Tracks actual Band SDK worker connection state and errors."""

    __tablename__ = "band_worker_status"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default="singleton")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DISCONNECTED")
    agent_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    room_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    room_subscribed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
