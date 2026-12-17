"""policy schema: synthetic payer policies, their dated versions and generated source documents.

Chunks and embeddings (Phase 2) will live in a separate `rag` schema and reference
policy_documents / policy_versions.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from denial_agent.domain.enums import (
    DocumentFormat,
    IngestionStatus,
    PolicyTopic,
    PolicyVersionStatus,
)

from .base import CORE, POLICY, Base, created_at_col, enum_check, uuid_pk

UUIDType = PG_UUID(as_uuid=True)


class PayerPolicy(Base):
    """A logical payer policy (stable identity across versions)."""

    __tablename__ = "payer_policies"
    __table_args__ = (enum_check("topic", PolicyTopic), {"schema": POLICY})

    id: Mapped[uuid.UUID] = uuid_pk()
    policy_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    payer_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{CORE}.payers.id"), nullable=False, index=True
    )
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = created_at_col()

    versions: Mapped[list[PolicyVersion]] = relationship(
        lazy="selectin", order_by="PolicyVersion.effective_date"
    )


class PolicyVersion(Base):
    """A dated version of a policy. Effective windows of one policy never overlap.

    The non-overlap rule is an EXCLUDE constraint (btree_gist) added in the migration.
    expiration_date is exclusive; NULL means open-ended.
    """

    __tablename__ = "policy_versions"
    __table_args__ = (
        enum_check("status", PolicyVersionStatus),
        CheckConstraint(
            "expiration_date IS NULL OR expiration_date > effective_date",
            name="effective_window_valid",
        ),
        UniqueConstraint("policy_id", "version_label"),
        {"schema": POLICY},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{POLICY}.payer_policies.id"), nullable=False, index=True
    )
    version_label: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiration_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_service_codes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    supersedes_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey(f"{POLICY}.policy_versions.id")
    )
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)


class PolicyDocument(Base):
    """A generated source file (PDF/Markdown/...) rendering a policy version."""

    __tablename__ = "policy_documents"
    __table_args__ = (
        enum_check("document_format", DocumentFormat),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint(
            "file_path NOT LIKE '/%' AND file_path NOT LIKE '%..%'", name="relative_path_only"
        ),
        {"schema": POLICY},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{POLICY}.policy_versions.id"), nullable=False, index=True
    )
    document_format: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    is_scanned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = created_at_col()


class DocumentIngestionRecord(Base):
    """Ingestion attempts for a policy document. Phase 1 only registers PENDING rows."""

    __tablename__ = "document_ingestion_records"
    __table_args__ = (enum_check("status", IngestionStatus), {"schema": POLICY})

    id: Mapped[uuid.UUID] = uuid_pk()
    policy_document_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey(f"{POLICY}.policy_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    pipeline_version: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(Text)
    error_detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()
