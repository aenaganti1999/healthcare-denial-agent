"""TASKS P1.10: a canary member ID (and other PHI / secrets) never reaches the log output."""

from __future__ import annotations

import io
import json
import logging
import sys
from collections.abc import Iterator

import pytest
import structlog

from denial_agent.observability.logging import (
    REDACTED,
    bind_context,
    clear_context,
    configure_logging,
    get_logger,
)

pytestmark = pytest.mark.unit

CANARY_MEMBER_ID = "CANARYMBR-7f3a91"
CANARY_NAME = "Zelda-Canary"
CANARY_DOB = "1901-02-03"
CANARY_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJjYW5hcnkifQ.c2lnbmF0dXJlLWNhbmFyeQ"
CANARIES = (CANARY_MEMBER_ID, CANARY_NAME, CANARY_DOB, CANARY_JWT, "canary-pw")


@pytest.fixture
def json_logs(monkeypatch: pytest.MonkeyPatch) -> Iterator[io.StringIO]:
    """Configure production-style JSON logging into an in-memory stderr."""
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stream)  # configure_logging binds sys.stderr
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    configure_logging("DEBUG", json_output=True)
    clear_context()
    yield stream
    clear_context()
    structlog.reset_defaults()
    root.handlers[:], root.level = saved_handlers, saved_level


def _events(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def test_sensitive_values_are_redacted(json_logs: io.StringIO) -> None:
    bind_context(request_id="req-1", member_id=CANARY_MEMBER_ID)
    log = get_logger("test")

    log.info(
        "claim_lookup",
        claim_number="CLM-0001",
        member_id=CANARY_MEMBER_ID,
        patient={"first_name": CANARY_NAME, "date_of_birth": CANARY_DOB, "sex": "F"},
        coverages=[{"member_id": CANARY_MEMBER_ID, "payer": "PAYER-A"}],
        note=f"forwarded header Authorization: Bearer {CANARY_JWT}",
        password="canary-pw",
    )
    raw = json_logs.getvalue()

    for canary in CANARIES:
        assert canary not in raw, f"{canary!r} leaked into logs"
    (event,) = [json.loads(line) for line in raw.splitlines() if line.strip()]
    assert event["member_id"] == REDACTED
    assert event["patient"] == {"first_name": REDACTED, "date_of_birth": REDACTED, "sex": "F"}
    assert event["coverages"] == [{"member_id": REDACTED, "payer": "PAYER-A"}]
    assert event["password"] == REDACTED


def test_non_sensitive_context_is_preserved(json_logs: io.StringIO) -> None:
    bind_context(request_id="req-2", tenant_id="tenant-a")

    get_logger("api", route="/health").info("request_done", claim_number="CLM-0002")

    (event,) = _events(json_logs)
    assert event["event"] == "request_done"
    assert event["component"] == "api"
    assert event["request_id"] == "req-2"
    assert event["tenant_id"] == "tenant-a"
    assert event["claim_number"] == "CLM-0002"
    assert event["level"] == "info"
    assert "timestamp" in event


def test_bare_jwt_in_free_text_is_redacted(json_logs: io.StringIO) -> None:
    get_logger("auth").warning("token_rejected", detail=f"token={CANARY_JWT}")

    (event,) = _events(json_logs)
    assert CANARY_JWT not in str(event)
    assert REDACTED in str(event["detail"])
