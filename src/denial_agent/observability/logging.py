"""Structured logging (structlog) with sensitive-field redaction.

Every event carries: timestamp (UTC ISO-8601), level, component, event (operation) and any
bound context (request_id, tenant_id, ...). Patient details, secrets and complete claim payloads
must never be logged; the redaction processor is a safety net, not a licence to log them.
The processor chain is OpenTelemetry-friendly: trace/span IDs can later be added as a processor.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Mapping, MutableMapping
from typing import Any, Final

import structlog
from structlog.typing import EventDict, WrappedLogger

REDACTED: Final = "[REDACTED]"
SENSITIVE_KEYS: Final = frozenset(
    {
        "first_name",
        "last_name",
        "middle_name",
        "full_name",
        "patient_name",
        "date_of_birth",
        "dob",
        "phone",
        "address",
        "member_id",
        "source_member_id_raw",
        "ssn",
        "email",
        "password",
        "secret",
        "jwt_secret",
        "token",
        "access_token",
        "authorization",
        "cookie",
    }
)
_BEARER_RE: Final = re.compile(r"(?i)bearer\s+[a-z0-9._\-]+")
_JWT_RE: Final = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")


def _redact_value(key: str, value: Any) -> Any:
    if key.lower() in SENSITIVE_KEYS:
        return REDACTED
    if isinstance(value, Mapping):
        return {k: _redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact_value(key, item) for item in value]
    if isinstance(value, str):
        return _JWT_RE.sub(REDACTED, _BEARER_RE.sub(f"Bearer {REDACTED}", value))
    return value


def redact_sensitive(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    for key in list(event_dict):
        event_dict[key] = _redact_value(key, event_dict[key])
    return event_dict


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    numeric_level = logging.getLevelNamesMapping()[level.upper()]
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_sensitive,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_output
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    structlog.configure(
        processors=[*shared, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )
    # Route stdlib loggers (uvicorn, alembic, sqlalchemy warnings) at the same level.
    logging.basicConfig(level=numeric_level, stream=sys.stderr, format="%(message)s", force=True)


def get_logger(component: str, **context: Any) -> structlog.stdlib.BoundLogger:
    logger: structlog.stdlib.BoundLogger = structlog.get_logger().bind(
        component=component, **context
    )
    return logger


def bind_context(**values: Any) -> None:
    structlog.contextvars.bind_contextvars(**values)


def clear_context() -> None:
    structlog.contextvars.clear_contextvars()


def current_context() -> MutableMapping[str, Any]:
    return structlog.contextvars.get_contextvars()
