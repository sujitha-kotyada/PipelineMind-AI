"""Hindsight memory observability and Band AI collaboration endpoints."""

import re

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent.orchestrator import (
    investigate_incident,
    retain_feedback_experience,
    retain_verified_incident_experience,
)
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.db.models import (
    BandMessageLog,
    BandWorkerStatus,
    FeedbackRecord,
    FeedbackType,
    Incident,
    IncidentStatus,
    MemoryOperationLog,
    VerificationStatus,
)
from app.db.session import get_db
from app.memory.hindsight_adapter import HindsightMemoryAdapter
from app.schemas.domain import (
    BandMessageIn,
    BandMessageOut,
    BandWorkerStatusIn,
    BandWorkerStatusOut,
    MemoryOperationLogOut,
    MemoryStatusOut,
)

router = APIRouter(prefix="/api", tags=["memory-and-band"])

_INCIDENT_CODE_RE = re.compile(r"\b(INC-\d{3,})\b", re.IGNORECASE)
_MENTION_RE = re.compile(r"@[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?")
_VERIFY_PREFIX_RE = re.compile(r"^\s*(?:verify|verified|confirm\s+fix|resolved)\s*:\s*", re.IGNORECASE)
_CORRECTION_PREFIX_RE = re.compile(r"^\s*(?:correction|correct|root\s+cause|fix)\s*:\s*", re.IGNORECASE)


def _strip_command_framing(text: str) -> str:
    """Remove command prefixes, incident codes, and @mentions for clean root-cause/fix text."""
    cleaned = _MENTION_RE.sub("", text)
    cleaned = _VERIFY_PREFIX_RE.sub("", cleaned)
    cleaned = _CORRECTION_PREFIX_RE.sub("", cleaned)
    cleaned = _INCIDENT_CODE_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :-")


def _resolve_band_target_incident(
    db: Session,
    *,
    room_id: str,
    content: str,
    explicit_incident_id: str | None,
) -> tuple[Incident | None, str | None]:
    """Resolve target incident strictly without global latest-incident fallback.

    Returns (incident, clarification_message).
    """
    # 1. Explicit API/UI incident_id
    if explicit_incident_id:
        inc = (
            db.query(Incident)
            .filter(
                (Incident.id == explicit_incident_id)
                | (Incident.incident_code == explicit_incident_id.upper())
            )
            .first()
        )
        if inc is None:
            return None, f"Incident '{explicit_incident_id}' was not found. Please specify a valid incident code (e.g. INC-001)."
        return inc, None

    # 2. Explicit INC-XXX code(s) in message content
    matches = list(dict.fromkeys(m.upper() for m in _INCIDENT_CODE_RE.findall(content)))
    if len(matches) > 1:
        return (
            None,
            f"Multiple incident codes detected ({', '.join(matches)}). "
            "Please specify a single incident code, e.g. 'correction: INC-001 <details>'.",
        )
    if len(matches) == 1:
        code = matches[0]
        inc = db.query(Incident).filter(Incident.incident_code == code).first()
        if inc is None:
            return None, f"Incident {code} was not found. Please check the incident code and try again."
        return inc, None

    # 3. Unambiguous recent room context ONLY (never a global DB fallback)
    recent_room_msgs = (
        db.query(BandMessageLog)
        .filter(BandMessageLog.room_id == room_id)
        .order_by(BandMessageLog.created_at.desc())
        .limit(6)
        .all()
    )
    recent_incident_ids = list(
        dict.fromkeys(m.incident_id for m in recent_room_msgs if m.incident_id is not None)
    )
    if len(recent_incident_ids) == 1:
        inc = db.query(Incident).filter(Incident.id == recent_incident_ids[0]).first()
        if inc is not None:
            return inc, None

    # 4. Ambiguous or missing context -> ask operator for explicit clarification
    known = db.query(Incident).order_by(Incident.incident_code.asc()).limit(8).all()
    if not known:
        return (
            None,
            "No incidents exist yet. Trigger a pipeline simulation or submit an incident first, "
            "then mention its code (e.g. INC-001) here.",
        )
    choices = ", ".join(f"{i.incident_code} ({i.pipeline_name})" for i in known)
    if len(recent_incident_ids) > 1:
        return (
            None,
            f"Multiple incidents were recently discussed in this room. Please specify which incident you mean "
            f"(e.g. 'correction: INC-001 <details>' or 'verify: INC-001 <fix summary>'). "
            f"Known incidents: {choices}.",
        )
    return (
        None,
        f"Which incident does this apply to? Please include the incident code "
        f"(e.g. 'Investigate INC-001', 'correction: INC-001 <details>', or 'verify: INC-001 <fix summary>'). "
        f"Known incidents: {choices}.",
    )


def _get_or_init_band_status(db: Session) -> BandWorkerStatus:
    row = db.query(BandWorkerStatus).filter(BandWorkerStatus.id == "singleton").first()
    if row is None:
        settings = get_settings()
        row = BandWorkerStatus(
            id="singleton",
            status="DISCONNECTED",
            room_id=settings.band_room_id,
            room_subscribed=False,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/memory/status", response_model=MemoryStatusOut)
def get_memory_status(db: Session = Depends(get_db)) -> MemoryStatusOut:
    """Report real Hindsight, Groq, and Band status plus recent memory calls."""
    settings = get_settings()
    adapter = HindsightMemoryAdapter(settings)
    ops = (
        db.query(MemoryOperationLog)
        .order_by(MemoryOperationLog.created_at.desc())
        .limit(30)
        .all()
    )
    groq_ok = bool(settings.groq_api_key and settings.groq_api_key.get_secret_value().strip())
    band_ok = bool(
        settings.band_agent_id
        and settings.band_api_key
        and settings.band_api_key.get_secret_value().strip()
    )
    band_row = _get_or_init_band_status(db)
    return MemoryStatusOut(
        configured=adapter.is_configured,
        base_url=settings.hindsight_base_url,
        bank_id=settings.hindsight_bank_id,
        llm_provider=settings.llm_provider,
        groq_configured=groq_ok,
        band_configured=band_ok,
        band_worker=BandWorkerStatusOut.model_validate(band_row),
        recent_operations=[MemoryOperationLogOut.model_validate(o) for o in ops],
    )


@router.get("/band/status", response_model=BandWorkerStatusOut)
def get_band_status(db: Session = Depends(get_db)) -> BandWorkerStatus:
    """Return latest reported Band worker connection and error status."""
    return _get_or_init_band_status(db)


@router.post("/band/status", response_model=BandWorkerStatusOut)
def update_band_status(
    payload: BandWorkerStatusIn,
    db: Session = Depends(get_db),
) -> BandWorkerStatus:
    """Receive live connection/error status updates from band_worker/worker.py."""
    row = _get_or_init_band_status(db)
    row.status = payload.status
    if payload.agent_name is not None:
        row.agent_name = payload.agent_name
    if payload.room_id is not None:
        row.room_id = payload.room_id
    row.room_subscribed = payload.room_subscribed
    row.last_error = redact_secrets(payload.last_error) if payload.last_error else None
    db.commit()
    db.refresh(row)
    return row


@router.get("/band/messages", response_model=list[BandMessageOut])
def list_band_messages(
    room_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[BandMessageLog]:
    """Retrieve Band collaboration room messages and operator corrections."""
    query = db.query(BandMessageLog)
    if room_id:
        query = query.filter(BandMessageLog.room_id == room_id)
    return query.order_by(BandMessageLog.created_at.asc()).all()


@router.post("/band/messages", response_model=list[BandMessageOut])
async def handle_band_message(
    payload: BandMessageIn,
    db: Session = Depends(get_db),
) -> list[BandMessageLog]:
    """Process an incoming Band room message from a human operator or Band worker.

    - Supports explicit incident codes (`correction: INC-001 ...`, `verify: INC-001 ...`).
    - Resolves omitted incident codes ONLY from unambiguous room conversation context.
    - Never falls back to an unrelated global latest incident; asks for clarification instead.
    """
    target_incident, clarification_msg = _resolve_band_target_incident(
        db,
        room_id=payload.room_id,
        content=payload.content,
        explicit_incident_id=payload.incident_id,
    )

    inbound = BandMessageLog(
        room_id=payload.room_id,
        incident_id=target_incident.id if target_incident else None,
        sender_type=payload.sender_type,
        sender_name=payload.sender_name,
        content=payload.content,
    )
    db.add(inbound)
    db.commit()
    db.refresh(inbound)

    created_messages = [inbound]

    if payload.sender_type != "human":
        return created_messages

    lowered = payload.content.lower()
    is_verification = bool(_VERIFY_PREFIX_RE.search(payload.content)) or any(
        f" {p}" in lowered for p in ("verify:", "verified:", "confirm fix:", "resolved:")
    )
    is_correction = bool(_CORRECTION_PREFIX_RE.search(payload.content)) or any(
        f" {p}" in lowered for p in ("correction:", "correct:", "root cause:", "fix:")
    )

    if target_incident is None:
        inbound.action_taken = "CLARIFICATION_REQUESTED"
        db.commit()
        reply = BandMessageLog(
            room_id=payload.room_id,
            incident_id=None,
            sender_type="agent",
            sender_name="PipelineMind Agent",
            content=clarification_msg
            or "Please specify the incident code (e.g. INC-001) so I can update the right incident.",
            action_taken="CLARIFICATION_REQUESTED",
        )
        db.add(reply)
        db.commit()
        db.refresh(reply)
        created_messages.append(reply)
        return created_messages

    if is_verification:
        cleaned_note = _strip_command_framing(payload.content)
        target_incident.confirmed_root_cause = (
            target_incident.confirmed_root_cause or cleaned_note
        )
        target_incident.resolution_summary = cleaned_note or target_incident.resolution_summary
        target_incident.verification_status = VerificationStatus.ENGINEER_VERIFIED.value
        target_incident.status = IncidentStatus.RESOLVED.value

        feedback = FeedbackRecord(
            incident_id=target_incident.id,
            feedback_type=FeedbackType.ACCEPT.value,
            correction=payload.content,
            actual_root_cause=target_incident.confirmed_root_cause,
            attempted_fix=target_incident.resolution_summary,
            fix_worked=True,
        )
        db.add(feedback)
        db.commit()
        db.refresh(feedback)

        retain_res = await retain_verified_incident_experience(
            db, target_incident, extra_notes=f"Verified via Band by {payload.sender_name}: {cleaned_note or payload.content}"
        )
        feedback.retained_in_hindsight = retain_res.status == "SUCCESS"
        feedback.hindsight_operation_id = retain_res.operation_id
        inbound.action_taken = "VERIFIED_RESOLUTION"
        inbound.retained_in_hindsight = retain_res.status == "SUCCESS"
        db.commit()

        reply_text = (
            f"Marked {target_incident.incident_code} ({target_incident.pipeline_name}) as "
            "ENGINEER_VERIFIED & RESOLVED. "
            + (
                "Verified lesson retained in Hindsight."
                if retain_res.status == "SUCCESS"
                else f"Hindsight retention status={retain_res.status} ({retain_res.error})."
            )
        )
        reply = BandMessageLog(
            room_id=payload.room_id,
            incident_id=target_incident.id,
            sender_type="agent",
            sender_name="PipelineMind Agent",
            content=reply_text,
            action_taken="RESOLUTION_VERIFIED",
            retained_in_hindsight=retain_res.status == "SUCCESS",
        )
        db.add(reply)
        db.commit()
        db.refresh(reply)
        created_messages.append(reply)
        return created_messages

    if is_correction:
        cleaned_corr = _strip_command_framing(payload.content)
        feedback = FeedbackRecord(
            incident_id=target_incident.id,
            feedback_type=FeedbackType.CORRECTION.value,
            correction=payload.content,
            actual_root_cause=cleaned_corr or payload.content,
        )
        db.add(feedback)
        db.commit()
        db.refresh(feedback)

        retain_res = await retain_feedback_experience(db, target_incident, feedback)
        inbound.action_taken = "RECORDED_CORRECTION"
        inbound.retained_in_hindsight = retain_res.status == "SUCCESS"
        db.commit()

        reply_text = (
            f"Recorded operator correction for {target_incident.incident_code} ({target_incident.pipeline_name}). "
            + (
                "Retained in Hindsight."
                if retain_res.status == "SUCCESS"
                else f"Saved in database; Hindsight retention status={retain_res.status} ({retain_res.error})."
            )
            + f" Reply with 'verify: {target_incident.incident_code} <fix summary>' once verified."
        )
        reply = BandMessageLog(
            room_id=payload.room_id,
            incident_id=target_incident.id,
            sender_type="agent",
            sender_name="PipelineMind Agent",
            content=reply_text,
            action_taken="CORRECTION_PROCESSED",
            retained_in_hindsight=retain_res.status == "SUCCESS",
        )
        db.add(reply)
        db.commit()
        db.refresh(reply)
        created_messages.append(reply)
        return created_messages

    # Otherwise investigate the incident with Memory ON and reply to the Band room
    rec = await investigate_incident(db, target_incident, memory_mode="ON", use_reflection=True)
    inbound.action_taken = "INVESTIGATED_INCIDENT"
    db.commit()

    evidence_ids = [
        e.get("metadata", {}).get("incident_code") or e.get("document_id") or e.get("memory_id")
        for e in (rec.evidence_json or [])[:3]
    ]
    evidence_str = ", ".join(str(x) for x in evidence_ids if x) or "none"
    reply_text = (
        f"[{target_incident.incident_code} | {target_incident.detected_category} | "
        f"Memory={rec.memory_status} | Confidence={rec.confidence}]\n"
        f"Recommended next step: {rec.proposed_action}\n"
        f"Evidence cited: {evidence_str}\n"
        f"Reply with 'correction: <details>' or 'verify: <fix summary>' to teach PipelineMind."
    )
    reply = BandMessageLog(
        room_id=payload.room_id,
        incident_id=target_incident.id,
        sender_type="agent",
        sender_name="PipelineMind Agent",
        content=reply_text,
        action_taken="POSTED_RECOMMENDATION",
    )
    db.add(reply)
    db.commit()
    db.refresh(reply)
    created_messages.append(reply)
    return created_messages
