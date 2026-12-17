"""Structured logging configuration with secret redaction."""

import logging
import re

_SECRET_PATTERN = re.compile(
    r"(?i)(password|passwd|secret|api[_-]?key|token|authorization)=([^\s,;]+)"
)
_URL_CREDS_PATTERN = re.compile(r"://([^:/\s]+):([^@/\s]+)@")


class SecretRedactingFilter(logging.Filter):
    """Mask credential patterns in log records before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(str(v)) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
        return True


def redact_secrets(text: str) -> str:
    """Redact common credential substrings and URL passwords."""
    masked = _SECRET_PATTERN.sub(r"\1=***", text)
    masked = _URL_CREDS_PATTERN.sub(r"://\1:***@", masked)
    return masked


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured formatting and secret redaction."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    if not root.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        root.addHandler(handler)
    else:
        for handler in root.handlers:
            handler.addFilter(SecretRedactingFilter())
