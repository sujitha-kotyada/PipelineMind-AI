"""Agent orchestration for Memory OFF/ON investigation, comparison, and retention."""

import json
from typing import Any

from sqlalchemy.orm import Session

from app.agent.classifier import classify_failure, sanitize_untrusted_logs
from app.agent.llm_provider import LLMReasoningAdapter
from app.db.models import (
    FailureCategory,
    FeedbackRecord,
    Incident,
    IncidentStatus,
    Recommendation,
    TroubleshootingAttempt,
    VerificationStatus,
)
from app.memory.hindsight_adapter import HindsightMemoryAdapter, HindsightRecallOutcome, HindsightRetainOutcome


def _build_recall_query(incident: Incident) -> str:
    return (
        f"ETL pipeline incident in {incident.pipeline_name} ({incident.source_system} -> "
        f"{incident.destination_system}), category {incident.detected_category}: "
        f"{incident.error_message}"
    )


def _extract_structured_memory_lists(
    recall_outcome: HindsightRecallOutcome,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    evidence: list[dict[str, Any]] = []
    failed_attempts: list[dict[str, Any]] = []
    successful_fixes: list[dict[str, Any]] = []

    for item in recall_outcome.items:
        entry = {
            "memory_id": item.memory_id,
            "type": item.memory_type,
            "text": item.text,
            "context": item.context,
            "tags": item.tags,
            "metadata": item.metadata,
            "occurred_start": item.occurred_start,
            "mentioned_at": item.mentioned_at,
            "document_id": item.document_id,
        }
        evidence.append(entry)
        lowered = item.text.lower()
        if "failed" in lowered or "unsuccessful" in lowered or item.metadata.get("outcome_type") == "FAILED_ATTEMPT":
            failed_attempts.append(entry)
        if (
            "verified" in lowered
            or "resolved" in lowered
            or item.metadata.get("outcome_type") == "VERIFIED_RESOLUTION"
        ):
            successful_fixes.append(entry)

    return evidence, failed_attempts, successful_fixes


async def investigate_incident(
    db: Session,
    incident: Incident,
    *,
    memory_mode: str = "ON",
    use_reflection: bool = True,
    memory_adapter: HindsightMemoryAdapter | None = None,
    llm_adapter: LLMReasoningAdapter | None = None,
) -> Recommendation:
    """Classify (if needed), optionally recall from Hindsight, and generate a Recommendation."""
    mem = memory_adapter or HindsightMemoryAdapter()
    llm = llm_adapter or LLMReasoningAdapter()

    sanitized_error = sanitize_untrusted_logs(incident.error_message)
    sanitized_logs = sanitize_untrusted_logs(incident.logs)

    classification = classify_failure(sanitized_error, sanitized_logs)
    incident.detected_category = classification.category.value
    incident.classification_confidence = classification.confidence.value
    incident.classification_reason = classification.reason
    if incident.status == IncidentStatus.OPEN.value:
        incident.status = IncidentStatus.INVESTIGATING.value

    if memory_mode == "OFF":
        recall_outcome = HindsightRecallOutcome(status="NOT_QUERIED")
        recall_mode = "none"
    else:
        recall_query = _build_recall_query(incident)
        recall_outcome = await mem.recall_relevant_experiences(
            db,
            incident_id=incident.id,
            query=recall_query,
            use_reflection=use_reflection,
            reflection_context=f"Current pipeline={incident.pipeline_name}, category={classification.category.value}",
        )
        recall_mode = "recall_reflect" if use_reflection else "recall"

    evidence, failed_attempts, successful_fixes = _extract_structured_memory_lists(recall_outcome)

    reasoning = await llm.generate_recommendation(
        incident_code=incident.incident_code,
        pipeline_name=incident.pipeline_name,
        source_system=incident.source_system,
        destination_system=incident.destination_system,
        category=classification.category,
        sanitized_error=sanitized_error,
        sanitized_logs=sanitized_logs,
        memory_mode=memory_mode,
        memory_status=recall_outcome.status,
        memories=recall_outcome.items,
        reflect_summary=recall_outcome.reflect_summary,
    )

    rec = Recommendation(
        incident_id=incident.id,
        memory_mode=memory_mode,
        recall_mode=recall_mode,
        provider_used=reasoning.provider_used,
        proposed_action=reasoning.proposed_action,
        explanation=reasoning.explanation,
        confidence=reasoning.confidence.value,
        uncertainty_notes=reasoning.uncertainty_notes,
        requires_human_approval=True,
        memory_status=recall_outcome.status,
        evidence_json=evidence,
        failed_attempts_json=failed_attempts,
        successful_fixes_json=successful_fixes,
        hindsight_reflect_summary=recall_outcome.reflect_summary,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    db.refresh(incident)
    return rec


async def compare_memory_off_vs_on(
    db: Session,
    incident: Incident,
    *,
    memory_adapter: HindsightMemoryAdapter | None = None,
    llm_adapter: LLMReasoningAdapter | None = None,
) -> dict[str, Any]:
    """Run the same incident with Memory OFF and Memory ON and return the observed diff."""
    rec_off = await investigate_incident(
        db,
        incident,
        memory_mode="OFF",
        use_reflection=False,
        memory_adapter=memory_adapter,
        llm_adapter=llm_adapter,
    )
    rec_on = await investigate_incident(
        db,
        incident,
        memory_mode="ON",
        use_reflection=True,
        memory_adapter=memory_adapter,
        llm_adapter=llm_adapter,
    )

    if rec_on.memory_status in {"UNAVAILABLE", "ERROR"}:
        diff_summary = (
            f"Memory ON could not retrieve Hindsight experiences (status={rec_on.memory_status}); "
            "configure HINDSIGHT_API_KEY to observe live memory-assisted differentiation."
        )
    elif len(rec_on.evidence_json) == 0:
        diff_summary = (
            "Memory ON queried Hindsight but found 0 relevant historical memories yet; "
            "resolve and retain a prior incident first to see memory-assisted improvements."
        )
    else:
        diff_summary = (
            f"Memory OFF used 0 historical records and proposed generic triage ({rec_off.confidence} confidence). "
            f"Memory ON retrieved {len(rec_on.evidence_json)} Hindsight record(s) "
            f"({len(rec_on.failed_attempts_json)} failed-attempt warning(s), "
            f"{len(rec_on.successful_fixes_json)} verified fix reference(s)) "
            f"and updated the recommendation accordingly."
        )

    return {
        "incident_id": incident.id,
        "incident_code": incident.incident_code,
        "memory_off": rec_off,
        "memory_on": rec_on,
        "evidence_count_off": len(rec_off.evidence_json),
        "evidence_count_on": len(rec_on.evidence_json),
        "difference_summary": diff_summary,
    }


async def retain_attempt_experience(
    db: Session,
    incident: Incident,
    attempt: TroubleshootingAttempt,
    *,
    memory_adapter: HindsightMemoryAdapter | None = None,
) -> HindsightRetainOutcome:
    """Retain a troubleshooting attempt (especially FAILED attempts) into Hindsight."""
    mem = memory_adapter or HindsightMemoryAdapter()
    content = (
        f"Incident {incident.incident_code} on pipeline {incident.pipeline_name} "
        f"({incident.source_system} -> {incident.destination_system}), "
        f"category {incident.detected_category}. "
        f"Error: {incident.error_message}. "
        f"Troubleshooting attempt: '{attempt.action}' | Result: {attempt.result} | "
        f"Reason: {attempt.reason or 'N/A'} | Conditions: {attempt.conditions or incident.environment} | "
        f"Notes: {attempt.notes or 'N/A'}."
    )
    outcome_type = "FAILED_ATTEMPT" if attempt.result == "FAILED" else f"ATTEMPT_{attempt.result}"
    res = await mem.retain_incident_experience(
        db,
        incident_id=incident.id,
        document_id=f"{incident.incident_code}-attempt-{attempt.id[:8]}",
        content=content,
        context=f"PipelineMind troubleshooting attempt on {incident.pipeline_name}",
        tags=[
            f"incident:{incident.incident_code}",
            f"pipeline:{incident.pipeline_name}",
            f"category:{incident.detected_category}",
            f"attempt:{attempt.result}",
        ],
        metadata={
            "incident_code": incident.incident_code,
            "pipeline_name": incident.pipeline_name,
            "category": incident.detected_category,
            "outcome_type": outcome_type,
        },
    )
    if res.status == "SUCCESS":
        attempt.retained_in_hindsight = True
        db.commit()
    return res


async def retain_verified_incident_experience(
    db: Session,
    incident: Incident,
    *,
    extra_notes: str = "",
    memory_adapter: HindsightMemoryAdapter | None = None,
) -> HindsightRetainOutcome:
    """Retain full verified incident experience (symptoms, failed attempts, root cause, verified fix)."""
    mem = memory_adapter or HindsightMemoryAdapter()
    attempts_summary = "; ".join(
        f"{a.action} -> {a.result} ({a.notes})" for a in incident.attempts
    ) or "None recorded"
    corrections_summary = "; ".join(
        f"{f.feedback_type}: {f.correction}" for f in incident.feedback_records if f.correction
    ) or "None"

    content = (
        f"Incident {incident.incident_code} ({incident.pipeline_name}, {incident.source_system} -> "
        f"{incident.destination_system}, env={incident.environment}). "
        f"Category: {incident.detected_category}. "
        f"Error: {incident.error_message}. "
        f"Attempts tried: {attempts_summary}. "
        f"Confirmed Root Cause: {incident.confirmed_root_cause or 'Unconfirmed'}. "
        f"Resolution: {incident.resolution_summary or 'Pending'}. "
        f"Verification Status: {incident.verification_status}. "
        f"Engineer Corrections: {corrections_summary}. "
        + (f"Notes: {extra_notes}" if extra_notes else "")
    )
    outcome_type = (
        "VERIFIED_RESOLUTION"
        if incident.verification_status != VerificationStatus.UNVERIFIED.value
        else "UNVERIFIED_OUTCOME"
    )
    doc_id = f"{incident.incident_code}-resolution"
    res = await mem.retain_incident_experience(
        db,
        incident_id=incident.id,
        document_id=doc_id,
        content=content,
        context=f"PipelineMind verified incident lesson for {incident.pipeline_name}",
        tags=[
            f"incident:{incident.incident_code}",
            f"pipeline:{incident.pipeline_name}",
            f"category:{incident.detected_category}",
            f"verification:{incident.verification_status}",
        ],
        metadata={
            "incident_code": incident.incident_code,
            "pipeline_name": incident.pipeline_name,
            "category": incident.detected_category,
            "verification_status": incident.verification_status,
            "outcome_type": outcome_type,
        },
    )
    if res.status == "SUCCESS":
        incident.retained_in_hindsight = True
        incident.hindsight_document_id = doc_id
        db.commit()
    return res


async def retain_feedback_experience(
    db: Session,
    incident: Incident,
    feedback: FeedbackRecord,
    *,
    memory_adapter: HindsightMemoryAdapter | None = None,
) -> HindsightRetainOutcome:
    """Retain engineer feedback or correction into Hindsight."""
    mem = memory_adapter or HindsightMemoryAdapter()
    content = (
        f"Engineer feedback ({feedback.feedback_type}) for {incident.incident_code} "
        f"({incident.pipeline_name}, {incident.detected_category}). "
        f"Correction/Notes: {feedback.correction or 'N/A'}. "
        f"Actual Root Cause: {feedback.actual_root_cause or 'N/A'}. "
        f"Attempted Fix: {feedback.attempted_fix or 'N/A'}. "
        f"Fix Worked: {feedback.fix_worked}."
    )
    res = await mem.retain_incident_experience(
        db,
        incident_id=incident.id,
        document_id=f"{incident.incident_code}-feedback-{feedback.id[:8]}",
        content=content,
        context="PipelineMind engineer feedback & correction",
        tags=[
            f"incident:{incident.incident_code}",
            f"pipeline:{incident.pipeline_name}",
            f"feedback:{feedback.feedback_type}",
        ],
        metadata={
            "incident_code": incident.incident_code,
            "pipeline_name": incident.pipeline_name,
            "category": incident.detected_category,
            "outcome_type": f"FEEDBACK_{feedback.feedback_type}",
        },
    )
    if res.status == "SUCCESS":
        feedback.retained_in_hindsight = True
        feedback.hindsight_operation_id = res.operation_id
        db.commit()
    return res
