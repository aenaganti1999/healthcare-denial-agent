"""agent schema: investigations, findings, evidence, events, human review and audit logs.

Phase 1 populates historical (already reviewed) investigations only; agent execution arrives
in Phase 5. investigation_events, review_decisions and audit_logs are append-only (UPDATE and
DELETE are not granted to application roles; see migration).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from denial_agent.domain.enums import (
    AuditOutcome,
    DenialCategory,
    EvidenceSufficiency,
    EvidenceType,
    FindingStatus,
    FindingType,
    InvestigationOrigin,
    InvestigationStatus,
    ReviewDecisionType,
    ReviewTaskStatus,
)

from .base import AGENT, AUTH, CORE, POLICY, Base, created_at_col, enum_check, uuid_pk

UUIDType = PG_UUID(as_uuid=True)


def _tenant_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUIDType, ForeignKey(f"{AUTH}.tenants.id"), nullable=False, index=True)


class Investigation(Base):
    """One investigation of one denied claim (historical import or agent-run)."""

    __tablename__ = "investigations"
    __table_args__ = (
        enum_check("origin", InvestigationOrigin),
        enum_check("status", InvestigationStatus),
        enum_check("root_cause_category", DenialCategory, nullable=True),
        enum_check("evidence_sufficiency", EvidenceSufficiency, nullable=True),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "claim_id"], [f"{CORE}.claims.tenant_id", f"{CORE}.claims.id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "initiated_by"], [f"{AUTH}.users.tenant_id", f"{AUTH}.users.id"]
        ),
        Index("ix_investigations_tenant_id_status", "tenant_id", "status"),
        {"schema": AGENT},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    initiated_by: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    root_cause_category: Mapped[str | None] = mapped_column(Text)
    evidence_sufficiency: Mapped[str | None] = mapped_column(Text)
    human_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")


class InvestigationFinding(Base):
    """A statement produced by an investigation, labelled confirmed/inferred/hypothesis/missing."""

    __tablename__ = "investigation_findings"
    __table_args__ = (
        enum_check("finding_type", FindingType),
        enum_check("status", FindingStatus),
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("investigation_id", "ordinal"),
        ForeignKeyConstraint(
            ["tenant_id", "investigation_id"],
            [f"{AGENT}.investigations.tenant_id", f"{AGENT}.investigations.id"],
            ondelete="CASCADE",
        ),
        {"schema": AGENT},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    ordinal: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    finding_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text)
    statement: Mapped[str] = mapped_column(Text, nullable=False)


class InvestigationEvidence(Base):
    """A piece of evidence cited by an investigation (structured record or policy section)."""

    __tablename__ = "investigation_evidence"
    __table_args__ = (
        enum_check("evidence_type", EvidenceType),
        ForeignKeyConstraint(
            ["tenant_id", "investigation_id"],
            [f"{AGENT}.investigations.tenant_id", f"{AGENT}.investigations.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "finding_id"],
            [f"{AGENT}.investigation_findings.tenant_id", f"{AGENT}.investigation_findings.id"],
        ),
        {"schema": AGENT},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    finding_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    evidence_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_table: Mapped[str | None] = mapped_column(Text)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    policy_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey(f"{POLICY}.policy_versions.id")
    )
    section_path: Mapped[str | None] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer)
    quote: Mapped[str | None] = mapped_column(Text)
    is_authoritative: Mapped[bool] = mapped_column(Boolean, nullable=False)


class InvestigationEvent(Base):
    """Append-only execution trace of an investigation (metadata only, no sensitive content)."""

    __tablename__ = "investigation_events"
    __table_args__ = (
        UniqueConstraint("investigation_id", "seq"),
        ForeignKeyConstraint(
            ["tenant_id", "investigation_id"],
            [f"{AGENT}.investigations.tenant_id", f"{AGENT}.investigations.id"],
        ),
        {"schema": AGENT},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")


class ReviewTask(Base):
    """A human review request bound to a specific proposed action and evidence version."""

    __tablename__ = "review_tasks"
    __table_args__ = (
        enum_check("status", ReviewTaskStatus),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "investigation_id"],
            [f"{AGENT}.investigations.tenant_id", f"{AGENT}.investigations.id"],
        ),
        Index("ix_review_tasks_tenant_id_status_priority", "tenant_id", "status", "priority"),
        {"schema": AGENT},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    action_hash: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_version: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_action: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="3")
    status: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    created_at: Mapped[datetime] = created_at_col()


class ReviewDecision(Base):
    """Append-only reviewer decision on a review task."""

    __tablename__ = "review_decisions"
    __table_args__ = (
        enum_check("decision", ReviewDecisionType),
        ForeignKeyConstraint(
            ["tenant_id", "review_task_id"],
            [f"{AGENT}.review_tasks.tenant_id", f"{AGENT}.review_tasks.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reviewer_id"], [f"{AUTH}.users.tenant_id", f"{AUTH}.users.id"]
        ),
        {"schema": AGENT},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_task_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    action_hash: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_version: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditLog(Base):
    """Append-only security/access audit trail (who accessed or changed what, and the outcome).

    Not row-level-security protected: written by the application for every tenant and read by
    auditors through an explicitly tenant-filtered query.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        enum_check("outcome", AuditOutcome),
        Index("ix_audit_logs_tenant_id_occurred_at", "tenant_id", "occurred_at"),
        Index("ix_audit_logs_resource_type_resource_id", "resource_type", "resource_id"),
        {"schema": AGENT},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType, ForeignKey(f"{AUTH}.tenants.id"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey(f"{AUTH}.users.id")
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")
    occurred_at: Mapped[datetime] = created_at_col()
