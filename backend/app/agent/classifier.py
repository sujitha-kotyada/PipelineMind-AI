"""Deterministic failure classifier and untrusted-log sanitizer.

Kept strictly separate from LLM reasoning so classification rules are transparent,
predictable, and resistant to prompt injection inside pipeline logs.
"""

from dataclasses import dataclass
import re

from app.db.models import ConfidenceLevel, FailureCategory

_INJECTION_PATTERNS = re.compile(
    r"(?i)(ignore\s+previous\s+instructions|system\s+prompt:|you\s+are\s+now|assistant:|<\s*/?system\s*>)"
)
_SECRET_PATTERNS = re.compile(
    r"(?i)(password|passwd|secret|api[_-]?key|token|bearer)\s*[:=]\s*[^\s,;\"']+"
)


@dataclass(frozen=True)
class ClassificationResult:
    """Deterministic classification output (distinct from confirmed root cause)."""

    category: FailureCategory
    confidence: ConfidenceLevel
    reason: str
    signals: list[str]


_CATEGORY_RULES: list[tuple[FailureCategory, list[str], str]] = [
    (
        FailureCategory.API_FAILURE,
        [
            "http 429",
            "too many requests",
            "rate limit",
            "apiratelimit",
            "contracterror",
            "endpoint",
            "http 502",
            "http 503",
            "http 504",
            "items_v3",
        ],
        "Matched upstream API HTTP/contract/rate-limit error patterns.",
    ),
    (
        FailureCategory.SCHEMA_MISMATCH,
        [
            "schemamismatch",
            "column",
            "not found in",
            "unknown field",
            "missing column",
            "schema change",
            "available source columns",
            "available source fields",
            "field mapping",
        ],
        "Matched schema/column mismatch or field-mapping error indicators.",
    ),
    (
        FailureCategory.MISSING_DATA,
        [
            "missingdataerror",
            "0 rows",
            "no rows",
            "empty partition",
            "expected >=",
            "missing file",
            "no records",
        ],
        "Matched missing or empty source data / partition indicators.",
    ),
    (
        FailureCategory.PERMISSION_ERROR,
        [
            "permission denied",
            "access denied",
            "unauthorized",
            "http 401",
            "http 403",
            "authentication failed",
            "insufficient privilege",
        ],
        "Matched authentication or authorization permission errors.",
    ),
    (
        FailureCategory.DATABASE_CONNECTION,
        [
            "could not connect",
            "connection refused",
            "could not translate host",
            "operationalerror",
            "fe_sendauth",
            "connection reset",
        ],
        "Matched database connectivity or host resolution errors.",
    ),
    (
        FailureCategory.RESOURCE_TIMEOUT,
        [
            "statement_timeout",
            "querytimeouterror",
            "timed out",
            "out of memory",
            "oomkilled",
            "exceeded statement_timeout",
        ],
        "Matched resource exhaustion or query timeout indicators.",
    ),
    (
        FailureCategory.TRANSFORMATION_ERROR,
        [
            "division by zero",
            "invalid input syntax",
            "cast error",
            "null value in column",
            "sqlstate",
            "syntax error at or near",
        ],
        "Matched SQL or data transformation execution error patterns.",
    ),
    (
        FailureCategory.DEPENDENCY_FAILURE,
        [
            "upstream task failed",
            "upstream dag",
            "dependency not met",
            "wait_for_upstream",
        ],
        "Matched upstream pipeline dependency failure indicators.",
    ),
]


def sanitize_untrusted_logs(text: str) -> str:
    """Strip prompt-injection markers and redact credential-like patterns from logs."""
    cleaned = _SECRET_PATTERNS.sub(r"\1=[REDACTED]", text or "")
    cleaned = _INJECTION_PATTERNS.sub("[FILTERED_DIRECTIVE]", cleaned)
    return cleaned


def classify_failure(error_message: str, logs: str = "") -> ClassificationResult:
    """Classify an incident deterministically into one of the 9 supported categories."""
    combined = f"{error_message}\n{logs}".lower()
    if len(combined.strip()) < 8:
        return ClassificationResult(
            category=FailureCategory.UNKNOWN,
            confidence=ConfidenceLevel.LOW,
            reason="Insufficient error message or log evidence to classify failure.",
            signals=[],
        )

    best_category = FailureCategory.UNKNOWN
    best_hits: list[str] = []
    best_reason = "No known failure pattern matched; manual investigation required."

    for category, keywords, reason in _CATEGORY_RULES:
        hits = [kw for kw in keywords if kw in combined]
        if len(hits) > len(best_hits):
            best_category = category
            best_hits = hits
            best_reason = reason

    if not best_hits:
        return ClassificationResult(
            category=FailureCategory.UNKNOWN,
            confidence=ConfidenceLevel.LOW,
            reason=best_reason,
            signals=[],
        )

    confidence = ConfidenceLevel.HIGH if len(best_hits) >= 2 else ConfidenceLevel.MEDIUM
    return ClassificationResult(
        category=best_category,
        confidence=confidence,
        reason=f"{best_reason} Matched signals: {', '.join(best_hits)}.",
        signals=best_hits,
    )
