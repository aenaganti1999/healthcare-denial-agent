"""Declarative base, naming conventions and column helpers shared by all ORM models."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, MetaData, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Schema names (see ARCHITECTURE.md §16 and DECISIONS.md ADR-017).
AUTH = "auth"
CORE = "core"
POLICY = "policy"
AGENT = "agent"
EVAL_TRUTH = "eval_truth"
ALL_SCHEMAS = (AUTH, CORE, POLICY, AGENT, EVAL_TRUTH)

# Tables with a tenant_id column protected by row-level security.
TENANT_SCOPED_TABLES: tuple[str, ...] = (
    f"{CORE}.patients",
    f"{CORE}.providers",
    f"{CORE}.patient_coverage",
    f"{CORE}.eligibility_records",
    f"{CORE}.claims",
    f"{CORE}.claim_line_items",
    f"{CORE}.claim_submissions",
    f"{CORE}.claim_status_history",
    f"{CORE}.prior_authorizations",
    f"{CORE}.authorization_service_codes",
    f"{CORE}.denial_records",
    f"{AGENT}.investigations",
    f"{AGENT}.investigation_findings",
    f"{AGENT}.investigation_evidence",
    f"{AGENT}.investigation_events",
    f"{AGENT}.review_tasks",
    f"{AGENT}.review_decisions",
)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def uuid_pk() -> Mapped[uuid.UUID]:
    """UUID primary key. Generators supply deterministic UUIDs; the DB default covers ad-hoc rows."""
    return mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )


def created_at_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def enum_check(column: str, enum_cls: type[StrEnum], *, nullable: bool = False) -> CheckConstraint:
    return in_check(column, [member.value for member in enum_cls], name=f"{column}_valid",
                    nullable=nullable)


def in_check(
    column: str, values: Iterable[str], *, name: str, nullable: bool = False
) -> CheckConstraint:
    quoted = ", ".join("'" + value.replace("'", "''") + "'" for value in values)
    expression = f"{column} IN ({quoted})"
    if nullable:
        expression = f"{column} IS NULL OR {expression}"
    return CheckConstraint(expression, name=name)
