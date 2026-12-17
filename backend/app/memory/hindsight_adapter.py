"""Real Hindsight integration adapter (hindsight-client==1.3.2).

Never simulates or fabricates Hindsight memories when credentials or the service
are unavailable. Every operation is logged to MemoryOperationLog for observability.
"""

from dataclasses import dataclass, field
import logging
from typing import Any

from hindsight_client import Hindsight
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import redact_secrets
from app.db.models import MemoryOperationLog

logger = logging.getLogger(__name__)


@dataclass
class RecalledMemoryItem:
    """Normalized memory item returned by Hindsight recall."""

    memory_id: str
    memory_type: str
    text: str
    context: str | None = None
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    occurred_start: str | None = None
    mentioned_at: str | None = None
    document_id: str | None = None


@dataclass
class HindsightRetainOutcome:
    status: str  # SUCCESS | UNAVAILABLE | ERROR
    operation_id: str | None = None
    items_count: int = 0
    error: str | None = None


@dataclass
class HindsightRecallOutcome:
    status: str  # RETRIEVED | NO_MATCH | UNAVAILABLE | ERROR
    items: list[RecalledMemoryItem] = field(default_factory=list)
    reflect_summary: str | None = None
    error: str | None = None


class HindsightMemoryAdapter:
    """Adapter encapsulating hindsight-client retain, recall, and reflect calls."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        """True when a Hindsight API key (or local non-cloud base_url) is configured."""
        key = self.settings.hindsight_api_key
        if key is not None and key.get_secret_value().strip():
            return True
        # Self-hosted Hindsight on localhost does not always require an API key
        base = self.settings.hindsight_base_url.lower()
        return base.startswith("http://localhost") or base.startswith("http://127.0.0.1")

    def _build_client(self) -> Hindsight:
        key = (
            self.settings.hindsight_api_key.get_secret_value().strip()
            if self.settings.hindsight_api_key is not None
            else None
        )
        return Hindsight(
            base_url=self.settings.hindsight_base_url,
            api_key=key or None,
            timeout=30.0,
            max_attempts=2,
        )

    def _log_op(
        self,
        db: Session,
        *,
        incident_id: str | None,
        operation: str,
        status: str,
        query_or_summary: str,
        result_count: int = 0,
        details_json: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        entry = MemoryOperationLog(
            incident_id=incident_id,
            operation=operation,
            bank_id=self.settings.hindsight_bank_id,
            status=status,
            query_or_summary=query_or_summary[:1000],
            result_count=result_count,
            details_json=details_json or {},
            error_message=redact_secrets(error_message) if error_message else None,
        )
        db.add(entry)
        db.commit()

    async def ensure_bank(self, db: Session | None = None) -> tuple[bool, str | None]:
        """Create or retrieve the configured Hindsight memory bank."""
        if not self.is_configured:
            err = "HINDSIGHT_API_KEY is not configured."
            if db is not None:
                self._log_op(
                    db,
                    incident_id=None,
                    operation="BANK_INIT",
                    status="UNAVAILABLE",
                    query_or_summary=self.settings.hindsight_bank_id,
                    error_message=err,
                )
            return False, err

        client = self._build_client()
        try:
            profile = await client.acreate_bank(
                bank_id=self.settings.hindsight_bank_id,
                name="PipelineMind AI Incident Memory",
                mission=(
                    "Preserve ETL/ELT pipeline incidents, failed troubleshooting attempts, "
                    "verified root causes, resolutions, and changed-condition lessons."
                ),
                enable_observations=True,
            )
            if db is not None:
                self._log_op(
                    db,
                    incident_id=None,
                    operation="BANK_INIT",
                    status="SUCCESS",
                    query_or_summary=f"bank={getattr(profile, 'bank_id', self.settings.hindsight_bank_id)}",
                    result_count=1,
                    details_json={"name": getattr(profile, "name", None)},
                )
            return True, None
        except Exception as exc:
            err = redact_secrets(str(exc))
            logger.warning("Hindsight bank init failed: %s", err)
            if db is not None:
                self._log_op(
                    db,
                    incident_id=None,
                    operation="BANK_INIT",
                    status="ERROR",
                    query_or_summary=self.settings.hindsight_bank_id,
                    error_message=err,
                )
            return False, err
        finally:
            if hasattr(client, "aclose"):
                await client.aclose()

    async def retain_incident_experience(
        self,
        db: Session,
        *,
        incident_id: str,
        document_id: str,
        content: str,
        context: str,
        tags: list[str],
        metadata: dict[str, str],
        timestamp: str | None = None,
    ) -> HindsightRetainOutcome:
        """Retain an incident attempt, resolution, or correction in Hindsight."""
        if not self.is_configured:
            err = "HINDSIGHT_API_KEY is not configured; experience saved in SQL DB only."
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RETAIN",
                status="UNAVAILABLE",
                query_or_summary=content[:300],
                details_json={"document_id": document_id, "tags": tags},
                error_message=err,
            )
            return HindsightRetainOutcome(status="UNAVAILABLE", error=err)

        client = self._build_client()
        try:
            resp = await client.aretain(
                bank_id=self.settings.hindsight_bank_id,
                content=content,
                context=context,
                document_id=document_id,
                tags=tags,
                metadata=metadata,
                timestamp=timestamp,
            )
            op_id = getattr(resp, "operation_id", None)
            items_count = int(getattr(resp, "items_count", 1) or 1)
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RETAIN",
                status="SUCCESS",
                query_or_summary=content[:300],
                result_count=items_count,
                details_json={
                    "document_id": document_id,
                    "operation_id": op_id,
                    "tags": tags,
                    "metadata": metadata,
                },
            )
            return HindsightRetainOutcome(
                status="SUCCESS",
                operation_id=op_id,
                items_count=items_count,
            )
        except Exception as exc:
            err = redact_secrets(str(exc))
            logger.warning("Hindsight aretain failed: %s", err)
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RETAIN",
                status="ERROR",
                query_or_summary=content[:300],
                details_json={"document_id": document_id, "tags": tags},
                error_message=err,
            )
            return HindsightRetainOutcome(status="ERROR", error=err)
        finally:
            if hasattr(client, "aclose"):
                await client.aclose()

    async def recall_relevant_experiences(
        self,
        db: Session,
        *,
        incident_id: str,
        query: str,
        use_reflection: bool = True,
        reflection_context: str | None = None,
    ) -> HindsightRecallOutcome:
        """Recall similar historical incident experiences (and optionally reflect) via Hindsight."""
        if not self.is_configured:
            err = "HINDSIGHT_API_KEY is not configured; Memory ON cannot query Hindsight."
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RECALL",
                status="UNAVAILABLE",
                query_or_summary=query,
                error_message=err,
            )
            return HindsightRecallOutcome(status="UNAVAILABLE", error=err)

        client = self._build_client()
        try:
            recall_resp = await client.arecall(
                bank_id=self.settings.hindsight_bank_id,
                query=query,
                budget="mid",
                max_tokens=2500,
                include_entities=True,
            )
            raw_results = getattr(recall_resp, "results", None) or []
            items: list[RecalledMemoryItem] = []
            for r in raw_results:
                items.append(
                    RecalledMemoryItem(
                        memory_id=str(getattr(r, "id", "")),
                        memory_type=str(getattr(r, "type", "experience") or "experience"),
                        text=str(getattr(r, "text", "")),
                        context=getattr(r, "context", None),
                        tags=list(getattr(r, "tags", None) or []),
                        metadata=dict(getattr(r, "metadata", None) or {}),
                        occurred_start=(
                            str(getattr(r, "occurred_start", None))
                            if getattr(r, "occurred_start", None) is not None
                            else None
                        ),
                        mentioned_at=(
                            str(getattr(r, "mentioned_at", None))
                            if getattr(r, "mentioned_at", None) is not None
                            else None
                        ),
                        document_id=getattr(r, "document_id", None),
                    )
                )

            recall_status = "RETRIEVED" if items else "NO_MATCH"
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RECALL",
                status="SUCCESS",
                query_or_summary=query,
                result_count=len(items),
                details_json={"matched_ids": [item.memory_id for item in items[:5]]},
            )

            reflect_summary: str | None = None
            if use_reflection and items:
                try:
                    reflect_resp = await client.areflect(
                        bank_id=self.settings.hindsight_bank_id,
                        query=query,
                        budget="low",
                        context=reflection_context,
                        include_facts=True,
                    )
                    # Verified in hindsight-client==1.3.2: ReflectResponse exposes `.text`
                    reflect_summary = getattr(reflect_resp, "text", None)
                    self._log_op(
                        db,
                        incident_id=incident_id,
                        operation="REFLECT",
                        status="SUCCESS",
                        query_or_summary=query,
                        result_count=1 if reflect_summary else 0,
                        details_json={"preview": (reflect_summary or "")[:240]},
                    )
                except Exception as ref_exc:
                    ref_err = redact_secrets(str(ref_exc))
                    logger.warning("Hindsight areflect failed: %s", ref_err)
                    self._log_op(
                        db,
                        incident_id=incident_id,
                        operation="REFLECT",
                        status="ERROR",
                        query_or_summary=query,
                        error_message=ref_err,
                    )

            return HindsightRecallOutcome(
                status=recall_status,
                items=items,
                reflect_summary=reflect_summary,
            )
        except Exception as exc:
            err = redact_secrets(str(exc))
            logger.warning("Hindsight arecall failed: %s", err)
            self._log_op(
                db,
                incident_id=incident_id,
                operation="RECALL",
                status="ERROR",
                query_or_summary=query,
                error_message=err,
            )
            return HindsightRecallOutcome(status="ERROR", error=err)
        finally:
            if hasattr(client, "aclose"):
                await client.aclose()
