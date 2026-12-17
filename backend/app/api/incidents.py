"""Incident management, AI recommendation, feedback, resolution, and Memory OFF/ON endpoints."""

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.agent.classifier import classify_failure, sanitize_untrusted_logs
from app.agent.orchestrator import (
    compare_memory_off_vs_on,
    investigate_incident,
    retain_attempt_experience,
    retain_feedback_experience,
    retain_verified_incident_experience,
)
from app.db.models import (
    FeedbackRecord,
    Incident,
    IncidentStatus,
    Pipeline,
    Recommendation,
    TroubleshootingAttempt,
    VerificationStatus,
)
from app.db.session import get_db
from app.simulator.engine import generate_next_incident_code
from app.schemas.domain import (
    AttemptCreate,
    AttemptOut,
    DashboardStatsOut,
    FeedbackCreate,
    FeedbackOut,
    IncidentCreate,
    IncidentDetailOut,
    IncidentSummaryOut,
    MemoryComparisonOut,
    RecommendationOut,
    RecommendRequest,
    ResolutionCreate,
)

router = APIRouter(prefix="/api", tags=["incidents"])


def _load_incident_or_404(db: Session, incident_id: str) -> Incident:
    incident = (
        db.query(Incident)
        .options(
            selectinload(Incident.attempts),
            selectinload(Incident.recommendations),
            selectinload(Incident.feedback_records),
        )
        .filter((Incident.id == incident_id) | (Incident.incident_code == incident_id))
        .first()
    )
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return incident


@router.get("/dashboard", response_model=DashboardStatsOut)
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsOut:
    """Return overview metrics for the engineering dashboard."""
    pipelines_count = db.query(Pipeline).count()
    incidents = db.query(Incident).order_by(Incident.created_at.desc()).all()
    recs = db.query(Recommendation).all()

    active_failures = sum(1 for i in incidents if i.status != IncidentStatus.RESOLVED.value)
    resolved_incidents = sum(1 for i in incidents if i.status == IncidentStatus.RESOLVED.value)
    verified_resolutions = sum(
        1 for i in incidents if i.verification_status != VerificationStatus.UNVERIFIED.value
    )
    retained_count = sum(1 for i in incidents if i.retained_in_hindsight)
    memory_recs = sum(
        1
        for r in recs
        if r.memory_mode == "ON" and r.memory_status == "RETRIEVED" and len(r.evidence_json or []) > 0
    )

    cat_counts = dict(Counter(i.detected_category for i in incidents))
    recent = [
        {
            "incident_id": i.id,
            "incident_code": i.incident_code,
            "pipeline_name": i.pipeline_name,
            "title": i.title,
            "detected_category": i.detected_category,
            "status": i.status,
            "verification_status": i.verification_status,
            "retained_in_hindsight": i.retained_in_hindsight,
            "created_at": i.created_at.isoformat(),
        }
        for i in incidents[:8]
    ]

    return DashboardStatsOut(
        total_pipelines=pipelines_count,
        total_incidents=len(incidents),
        active_failures=active_failures,
        resolved_incidents=resolved_incidents,
        verified_resolutions=verified_resolutions,
        hindsight_retained_count=retained_count,
        memory_assisted_recommendations=memory_recs,
        category_breakdown=cat_counts,
        recent_activity=recent,
        is_synthetic_dataset=True,
    )


@router.post("/incidents", response_model=IncidentDetailOut, status_code=status.HTTP_201_CREATED)
def create_incident(payload: IncidentCreate, db: Session = Depends(get_db)) -> Incident:
    """Create and deterministically classify a new pipeline incident."""
    clean_err = sanitize_untrusted_logs(payload.error_message)
    clean_logs = sanitize_untrusted_logs(payload.logs)
    classification = classify_failure(clean_err, clean_logs)

    resolved_pipeline_id = payload.pipeline_id
    if resolved_pipeline_id is not None:
        pipe = db.query(Pipeline).filter(Pipeline.id == resolved_pipeline_id).first()
        if pipe is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found")
    else:
        pipe = db.query(Pipeline).filter(Pipeline.name == payload.pipeline_name).first()
        if pipe is not None:
            resolved_pipeline_id = pipe.id

    incident = Incident(
        incident_code=generate_next_incident_code(db),
        pipeline_id=resolved_pipeline_id,
        pipeline_name=payload.pipeline_name,
        source_system=payload.source_system,
        destination_system=payload.destination_system,
        environment=payload.environment,
        title=payload.title,
        description=payload.description,
        error_message=clean_err,
        logs=clean_logs,
        pipeline_context_json=payload.pipeline_context_json,
        detected_category=classification.category.value,
        classification_confidence=classification.confidence.value,
        classification_reason=classification.reason,
        is_synthetic=payload.is_synthetic,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)
    return _load_incident_or_404(db, incident.id)


@router.get("/incidents", response_model=list[IncidentSummaryOut])
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    pipeline_name: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Incident]:
    """List incidents with optional status, category, and pipeline filters."""
    query = db.query(Incident)
    if status_filter:
        query = query.filter(Incident.status == status_filter)
    if category:
        query = query.filter(Incident.detected_category == category)
    if pipeline_name:
        query = query.filter(Incident.pipeline_name == pipeline_name)
    return query.order_by(Incident.created_at.desc()).all()


@router.get("/incidents/{incident_id}", response_model=IncidentDetailOut)
def get_incident(incident_id: str, db: Session = Depends(get_db)) -> Incident:
    """Retrieve full incident details including attempts, recommendations, and feedback."""
    return _load_incident_or_404(db, incident_id)


@router.post("/incidents/{incident_id}/recommend", response_model=RecommendationOut)
async def recommend_for_incident(
    incident_id: str,
    payload: RecommendRequest,
    db: Session = Depends(get_db),
) -> Recommendation:
    """Generate an AI troubleshooting recommendation with Memory ON or OFF."""
    incident = _load_incident_or_404(db, incident_id)
    return await investigate_incident(
        db,
        incident,
        memory_mode=payload.memory_mode,
        use_reflection=payload.use_reflection,
    )


@router.post("/incidents/{incident_id}/compare", response_model=MemoryComparisonOut)
async def compare_incident_memory(
    incident_id: str,
    db: Session = Depends(get_db),
) -> MemoryComparisonOut:
    """Run the same incident with Memory OFF and Memory ON to compare recommendations & evidence."""
    incident = _load_incident_or_404(db, incident_id)
    result = await compare_memory_off_vs_on(db, incident)
    return MemoryComparisonOut(
        incident_id=result["incident_id"],
        incident_code=result["incident_code"],
        memory_off=RecommendationOut.model_validate(result["memory_off"]),
        memory_on=RecommendationOut.model_validate(result["memory_on"]),
        evidence_count_off=result["evidence_count_off"],
        evidence_count_on=result["evidence_count_on"],
        difference_summary=result["difference_summary"],
    )


@router.post("/incidents/{incident_id}/attempts", response_model=AttemptOut)
async def record_attempt(
    incident_id: str,
    payload: AttemptCreate,
    db: Session = Depends(get_db),
) -> TroubleshootingAttempt:
    """Record a troubleshooting attempt (e.g., FAILED restart) and optionally retain in Hindsight."""
    incident = _load_incident_or_404(db, incident_id)
    attempt = TroubleshootingAttempt(
        incident_id=incident.id,
        action=payload.action,
        reason=payload.reason,
        conditions=payload.conditions or incident.environment,
        result=payload.result.value,
        notes=payload.notes,
    )
    db.add(attempt)
    if incident.status == IncidentStatus.OPEN.value:
        incident.status = IncidentStatus.INVESTIGATING.value
    db.commit()
    db.refresh(attempt)

    if payload.retain_to_hindsight:
        await retain_attempt_experience(db, incident, attempt)
        db.refresh(attempt)

    return attempt


@router.post("/incidents/{incident_id}/feedback", response_model=FeedbackOut)
async def submit_feedback(
    incident_id: str,
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
) -> FeedbackRecord:
    """Record engineer feedback/correction on a recommendation and retain in Hindsight."""
    incident = _load_incident_or_404(db, incident_id)
    if payload.recommendation_id is not None:
        rec = (
            db.query(Recommendation)
            .filter(
                Recommendation.id == payload.recommendation_id,
                Recommendation.incident_id == incident.id,
            )
            .first()
        )
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found for this incident",
            )
    feedback = FeedbackRecord(
        incident_id=incident.id,
        recommendation_id=payload.recommendation_id,
        feedback_type=payload.feedback_type.value,
        correction=payload.correction,
        actual_root_cause=payload.actual_root_cause,
        attempted_fix=payload.attempted_fix,
        fix_worked=payload.fix_worked,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)

    if payload.retain_in_hindsight:
        await retain_feedback_experience(db, incident, feedback)
        db.refresh(feedback)

    return feedback


@router.post("/incidents/{incident_id}/resolution", response_model=IncidentDetailOut)
async def record_resolution(
    incident_id: str,
    payload: ResolutionCreate,
    db: Session = Depends(get_db),
) -> Incident:
    """Record confirmed root cause and resolution.

    Safety rule (BR-01): An incident is marked RESOLVED only when verification_status
    is ENGINEER_VERIFIED or SIMULATION_VERIFIED. Unverified suggestions stay INVESTIGATING.
    """
    incident = _load_incident_or_404(db, incident_id)
    incident.confirmed_root_cause = payload.confirmed_root_cause
    incident.resolution_summary = payload.resolution_summary
    incident.verification_status = payload.verification_status.value
    if payload.verification_status != VerificationStatus.UNVERIFIED:
        incident.status = IncidentStatus.RESOLVED.value
    else:
        incident.status = IncidentStatus.INVESTIGATING.value
    db.commit()

    if payload.retain_in_hindsight and payload.verification_status != VerificationStatus.UNVERIFIED:
        await retain_verified_incident_experience(db, incident, extra_notes=payload.notes)

    return _load_incident_or_404(db, incident.id)


@router.post("/incidents/{incident_id}/retain")
async def retain_incident_to_hindsight(
    incident_id: str,
    db: Session = Depends(get_db),
) -> dict[str, str | bool | None]:
    """Explicitly retain or retry retaining an incident's experience in Hindsight."""
    incident = _load_incident_or_404(db, incident_id)
    res = await retain_verified_incident_experience(db, incident)
    return {
        "incident_code": incident.incident_code,
        "status": res.status,
        "operation_id": res.operation_id,
        "retained_in_hindsight": incident.retained_in_hindsight,
        "error": res.error,
    }
