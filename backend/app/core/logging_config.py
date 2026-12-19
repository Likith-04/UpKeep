import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

REDACTED_KEYS = frozenset(
    {
        "password",
        "secret",
        "token",
        "cookie",
        "authorization",
        "database_url",
        "client_secret",
        "csrf_token",
    }
)


def _sanitize_value(key: str, value: Any) -> Any:
    lowered = key.lower()
    if any(sensitive in lowered for sensitive in REDACTED_KEYS):
        return "[REDACTED]"
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Structured JSON stdout formatter compatible with Google Cloud Logging."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        event = getattr(record, "event", None)
        if event:
            payload["event"] = event
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            for k, v in fields.items():
                payload[k] = _sanitize_value(str(k), v)
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    """Emit structured JSON logs to stdout for container & Cloud Run log capture."""
    root = logging.getLogger()
    if any(isinstance(h.formatter, StructuredJsonFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers = [handler]
    root.setLevel(logging.INFO)


def log_event(logger: logging.Logger, level: int, event: str, message: str, **fields: Any) -> None:
    logger.log(level, message, extra={"event": event, "fields": fields})
