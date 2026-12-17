"""Typed error contracts shared by services (and later by agent/MCP tools).

Services raise these; the API layer maps them to HTTP responses. Messages must never contain
patient details or other sensitive claim content.
"""

from typing import Any


class DomainError(Exception):
    """Base class. `code` is a stable machine-readable identifier."""

    code: str = "domain_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidRequestError(DomainError):
    code = "invalid_request"


class NotFoundError(DomainError):
    code = "not_found"


class ClaimNotFoundError(NotFoundError):
    code = "claim_not_found"


class PayerNotFoundError(NotFoundError):
    code = "payer_not_found"


class AuthenticationError(DomainError):
    code = "unauthenticated"


class AccessDeniedError(DomainError):
    code = "forbidden"


class DependencyUnavailableError(DomainError):
    """A required backing service (e.g. the database) is unreachable."""

    code = "dependency_unavailable"
