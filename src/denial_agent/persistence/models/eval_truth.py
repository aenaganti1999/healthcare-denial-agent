"""eval_truth schema: ground-truth labels, split assignments and planted anomalies.

ISOLATION CONTRACT: no application or agent database role is granted any privilege on this
schema (only da_eval). Nothing in core/policy/agent references these tables, so operational
queries cannot join to them. See SECURITY.md T12 and DECISIONS.md ADR-014.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from denial_agent.domain.enums import EvalSplit, ExpectedOutcome, Scenario

from .base import EVAL_TRUTH, Base, enum_check, uuid_pk

UUIDType = PG_UUID(as_uuid=True)


class DatasetManifest(Base):
    """Provenance of a generated dataset (seed, size, generator version, content checksum)."""

    __tablename__ = "dataset_manifests"
    __table_args__ = {"schema": EVAL_TRUTH}

    dataset_name: Mapped[str] = mapped_column(Text, primary_key=True)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    size_name: Mapped[str] = mapped_column(Text, nullable=False)
    claim_count: Mapped[int] = mapped_column(Integer, nullable=False)
    generator_version: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    loaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClaimLabel(Base):
    """Ground truth for one claim. Deliberately NOT foreign-keyed to core (no join path)."""

    __tablename__ = "claim_labels"
    __table_args__ = (
        enum_check("scenario", Scenario),
        enum_check("expected_outcome", ExpectedOutcome),
        enum_check("split", EvalSplit),
        {"schema": EVAL_TRUTH},
    )

    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True)
    claim_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    dataset_name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    scenario: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    variant: Mapped[str | None] = mapped_column(Text)
    expected_root_causes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    expected_outcome: Mapped[str] = mapped_column(Text, nullable=False)
    expected_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    applicable_policy_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    applicable_policy_versions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    expected_corrective_actions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    human_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    evidence_sufficient: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False)
    split: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    split_group: Mapped[str] = mapped_column(Text, nullable=False)


class IntentionalAnomaly(Base):
    """A data-quality issue planted on purpose, so validation can tell it apart from a bug."""

    __tablename__ = "intentional_anomalies"
    __table_args__ = (
        UniqueConstraint("dataset_name", "table_name", "record_id", "anomaly_type"),
        {"schema": EVAL_TRUTH},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_name: Mapped[str] = mapped_column(Text, nullable=False)
    table_name: Mapped[str] = mapped_column(Text, nullable=False)
    record_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    anomaly_type: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class PolicyConflict(Base):
    """A deliberately planted contradiction between two synthetic policy versions."""

    __tablename__ = "policy_conflicts"
    __table_args__ = {"schema": EVAL_TRUTH}

    id: Mapped[uuid.UUID] = uuid_pk()
    conflict_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    payer_code: Mapped[str] = mapped_column(Text, nullable=False)
    policy_code_a: Mapped[str] = mapped_column(Text, nullable=False)
    policy_code_b: Mapped[str] = mapped_column(Text, nullable=False)
    service_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
