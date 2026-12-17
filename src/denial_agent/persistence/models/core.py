"""core schema: synthetic healthcare entities, claims, authorizations and denials.

Tenant ownership consistency is enforced physically: child rows reference parents through
composite foreign keys (tenant_id, parent_id) -> parent (tenant_id, id), so a claim can never
point at another tenant's patient, provider or coverage.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from denial_agent.domain.enums import (
    AuthorizationStatus,
    ClaimStatus,
    ClaimType,
    CodeSystem,
    DenialCategory,
    EligibilitySource,
    EligibilityStatus,
    FrequencyCode,
    GroupCode,
    LineStatus,
    NetworkStatus,
    PayerType,
    PlanType,
    ProviderType,
    RarcType,
    Sex,
    StatusSource,
    SubmissionStatus,
    SubscriberRelationship,
)

from .base import AUTH, CORE, Base, created_at_col, enum_check, uuid_pk

UUIDType = PG_UUID(as_uuid=True)
Money = Numeric(12, 2)


def _tenant_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUIDType, ForeignKey(f"{AUTH}.tenants.id"), nullable=False, index=True)


# --------------------------------------------------------------------------- reference data
class Payer(Base):
    """A (synthetic) health insurance payer. Shared reference data, not tenant-owned."""

    __tablename__ = "payers"
    __table_args__ = (
        enum_check("payer_type", PayerType),
        CheckConstraint("timely_filing_days > 0", name="timely_filing_positive"),
        CheckConstraint("corrected_claim_days > 0", name="corrected_claim_positive"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    payer_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    payer_type: Mapped[str] = mapped_column(Text, nullable=False)
    timely_filing_days: Mapped[int] = mapped_column(Integer, nullable=False)
    corrected_claim_days: Mapped[int] = mapped_column(Integer, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = created_at_col()


class InsurancePlan(Base):
    """A benefit plan offered by a payer."""

    __tablename__ = "insurance_plans"
    __table_args__ = (enum_check("plan_type", PlanType), {"schema": CORE})

    id: Mapped[uuid.UUID] = uuid_pk()
    payer_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{CORE}.payers.id"), nullable=False, index=True
    )
    plan_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    plan_type: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class CarcCode(Base):
    """Claim Adjustment Reason Code. Descriptions are SYNTHETIC paraphrases (ADR-015)."""

    __tablename__ = "carc_codes"
    __table_args__ = {"schema": CORE}

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_synthetic_description: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )


class RarcCode(Base):
    """Remittance Advice Remark Code. Descriptions are SYNTHETIC paraphrases (ADR-015)."""

    __tablename__ = "rarc_codes"
    __table_args__ = (enum_check("rarc_type", RarcType), {"schema": CORE})

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rarc_type: Mapped[str] = mapped_column(Text, nullable=False)
    is_synthetic_description: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )


class DenialCodeMapping(Base):
    """Maps a CARC (optionally with a RARC) to candidate denial categories for investigation.

    One code can map to several categories; the investigation must disambiguate using claim data.
    """

    __tablename__ = "denial_code_mappings"
    __table_args__ = (
        enum_check("denial_category", DenialCategory),
        UniqueConstraint(
            "carc_code", "rarc_code", "denial_category", postgresql_nulls_not_distinct=True
        ),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    carc_code: Mapped[str] = mapped_column(
        Text, ForeignKey(f"{CORE}.carc_codes.code"), nullable=False, index=True
    )
    rarc_code: Mapped[str | None] = mapped_column(Text, ForeignKey(f"{CORE}.rarc_codes.code"))
    denial_category: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    notes: Mapped[str | None] = mapped_column(Text)


# --------------------------------------------------------------------------- tenant-owned entities
class Patient(Base):
    """A synthetic patient registered with a tenant. Contains PHI-like synthetic fields."""

    __tablename__ = "patients"
    __table_args__ = (
        enum_check("sex", Sex),
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "mrn"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    mrn: Mapped[str] = mapped_column(Text, nullable=False)
    first_name: Mapped[str] = mapped_column(Text, nullable=False)
    middle_name: Mapped[str | None] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text, nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    sex: Mapped[str] = mapped_column(Text, nullable=False)
    address_state: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = created_at_col()


class Provider(Base):
    """A rendering/billing provider belonging to a tenant. NPIs are synthetic (9-prefixed)."""

    __tablename__ = "providers"
    __table_args__ = (
        enum_check("provider_type", ProviderType),
        enum_check("network_status", NetworkStatus),
        CheckConstraint("npi ~ '^[0-9]{10}$'", name="npi_format"),
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "npi"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    npi: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    provider_type: Mapped[str] = mapped_column(Text, nullable=False)
    specialty: Mapped[str] = mapped_column(Text, nullable=False)
    network_status: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()


class PatientCoverage(Base):
    """A coverage period: patient enrolled in a plan with a coordination-of-benefits order."""

    __tablename__ = "patient_coverage"
    __table_args__ = (
        enum_check("relationship_to_subscriber", SubscriberRelationship),
        CheckConstraint("coverage_order BETWEEN 1 AND 3", name="coverage_order_range"),
        CheckConstraint(
            "termination_date IS NULL OR termination_date >= effective_date",
            name="coverage_dates_ordered",
        ),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "patient_id"], [f"{CORE}.patients.tenant_id", f"{CORE}.patients.id"]
        ),
        Index("ix_patient_coverage_member_id", "member_id"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    patient_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{CORE}.insurance_plans.id"), nullable=False, index=True
    )
    member_id: Mapped[str] = mapped_column(Text, nullable=False)
    group_number: Mapped[str | None] = mapped_column(Text)
    coverage_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    relationship_to_subscriber: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    termination_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at_col()

    plan: Mapped[InsurancePlan] = relationship(lazy="joined")


class EligibilityRecord(Base):
    """One eligibility verification event (e.g. a 270/271 exchange) for a coverage."""

    __tablename__ = "eligibility_records"
    __table_args__ = (
        enum_check("status", EligibilityStatus),
        enum_check("source", EligibilitySource),
        ForeignKeyConstraint(
            ["tenant_id", "coverage_id"],
            [f"{CORE}.patient_coverage.tenant_id", f"{CORE}.patient_coverage.id"],
        ),
        Index(
            "ix_eligibility_records_coverage_id_checked_for_date", "coverage_id", "checked_for_date"
        ),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    coverage_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    checked_for_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_member_id_raw: Mapped[str | None] = mapped_column(Text)
    response_note: Mapped[str | None] = mapped_column(Text)


class Claim(Base):
    """A claim header (one encounter billed to one payer coverage)."""

    __tablename__ = "claims"
    __table_args__ = (
        enum_check("claim_type", ClaimType),
        enum_check("current_status", ClaimStatus),
        CheckConstraint("service_date_to >= service_date_from", name="service_dates_ordered"),
        CheckConstraint("total_billed >= 0 AND total_paid >= 0", name="amounts_non_negative"),
        CheckConstraint("total_paid <= total_billed", name="paid_not_above_billed"),
        CheckConstraint("claim_number ~ '^CLM-[0-9]{10}$'", name="claim_number_format"),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "patient_id"], [f"{CORE}.patients.tenant_id", f"{CORE}.patients.id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "provider_id"], [f"{CORE}.providers.tenant_id", f"{CORE}.providers.id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "coverage_id"],
            [f"{CORE}.patient_coverage.tenant_id", f"{CORE}.patient_coverage.id"],
        ),
        Index("ix_claims_tenant_id_current_status", "tenant_id", "current_status"),
        Index("ix_claims_payer_id_service_date_from", "payer_id", "service_date_from"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    provider_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    coverage_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    payer_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{CORE}.payers.id"), nullable=False
    )
    claim_type: Mapped[str] = mapped_column(Text, nullable=False)
    service_date_from: Mapped[date] = mapped_column(Date, nullable=False)
    service_date_to: Mapped[date] = mapped_column(Date, nullable=False)
    place_of_service: Mapped[str | None] = mapped_column(Text)
    primary_diagnosis_code: Mapped[str] = mapped_column(Text, nullable=False)
    diagnosis_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    submitted_auth_number: Mapped[str | None] = mapped_column(Text, index=True)
    total_billed: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_allowed: Mapped[Decimal | None] = mapped_column(Money)
    total_paid: Mapped[Decimal] = mapped_column(Money, nullable=False)
    current_status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at_col()

    payer: Mapped[Payer] = relationship(lazy="joined")


class ClaimLineItem(Base):
    """A service line on a claim (one procedure code with units and amounts)."""

    __tablename__ = "claim_line_items"
    __table_args__ = (
        enum_check("code_system", CodeSystem),
        enum_check("line_status", LineStatus),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("units >= 1", name="units_positive"),
        CheckConstraint(
            "billed_amount >= 0 AND paid_amount >= 0 AND paid_amount <= billed_amount",
            name="line_amounts_valid",
        ),
        UniqueConstraint("claim_id", "line_number"),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "claim_id"],
            [f"{CORE}.claims.tenant_id", f"{CORE}.claims.id"],
            ondelete="CASCADE",
        ),
        Index("ix_claim_line_items_procedure_code", "procedure_code"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    line_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    procedure_code: Mapped[str] = mapped_column(Text, nullable=False)
    code_system: Mapped[str] = mapped_column(Text, nullable=False)
    modifiers: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    diagnosis_pointers: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), nullable=False)
    units: Mapped[int] = mapped_column(Integer, nullable=False)
    billed_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    allowed_amount: Mapped[Decimal | None] = mapped_column(Money)
    paid_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    line_status: Mapped[str] = mapped_column(Text, nullable=False)


class ClaimSubmission(Base):
    """Each transmission of a claim to the payer (original, replacement, void)."""

    __tablename__ = "claim_submissions"
    __table_args__ = (
        enum_check("frequency_code", FrequencyCode),
        enum_check("submission_status", SubmissionStatus),
        CheckConstraint("received_date >= submitted_date", name="received_after_submitted"),
        UniqueConstraint("claim_id", "submission_number"),
        ForeignKeyConstraint(
            ["tenant_id", "claim_id"],
            [f"{CORE}.claims.tenant_id", f"{CORE}.claims.id"],
            ondelete="CASCADE",
        ),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    submission_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    frequency_code: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_date: Mapped[date] = mapped_column(Date, nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    clearinghouse_trace_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    attachment_types: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    submission_status: Mapped[str] = mapped_column(Text, nullable=False)


class ClaimStatusHistory(Base):
    """Append-only lifecycle events for a claim."""

    __tablename__ = "claim_status_history"
    __table_args__ = (
        enum_check("source", StatusSource),
        ForeignKeyConstraint(
            ["tenant_id", "claim_id"],
            [f"{CORE}.claims.tenant_id", f"{CORE}.claims.id"],
            ondelete="CASCADE",
        ),
        Index("ix_claim_status_history_claim_id_status_at", "claim_id", "status_at"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    status_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)


class PriorAuthorization(Base):
    """A prior authorization request/decision. Validity window may be incomplete (source data)."""

    __tablename__ = "prior_authorizations"
    __table_args__ = (
        enum_check("status", AuthorizationStatus),
        CheckConstraint(
            "valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from",
            name="validity_ordered",
        ),
        UniqueConstraint("payer_id", "auth_number"),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "patient_id"], [f"{CORE}.patients.tenant_id", f"{CORE}.patients.id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "provider_id"], [f"{CORE}.providers.tenant_id", f"{CORE}.providers.id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "coverage_id"],
            [f"{CORE}.patient_coverage.tenant_id", f"{CORE}.patient_coverage.id"],
        ),
        Index("ix_prior_authorizations_patient_id_valid_from", "patient_id", "valid_from"),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    auth_number: Mapped[str] = mapped_column(Text, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    provider_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    coverage_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    payer_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey(f"{CORE}.payers.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    requested_date: Mapped[date] = mapped_column(Date, nullable=False)
    decision_date: Mapped[date | None] = mapped_column(Date)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    units_approved: Mapped[int | None] = mapped_column(Integer)

    service_codes: Mapped[list[AuthorizationServiceCode]] = relationship(
        lazy="selectin", order_by="AuthorizationServiceCode.procedure_code"
    )


class AuthorizationServiceCode(Base):
    """Procedure codes approved under an authorization."""

    __tablename__ = "authorization_service_codes"
    __table_args__ = (
        CheckConstraint("units_approved IS NULL OR units_approved >= 1", name="units_positive"),
        UniqueConstraint("authorization_id", "procedure_code"),
        ForeignKeyConstraint(
            ["tenant_id", "authorization_id"],
            [f"{CORE}.prior_authorizations.tenant_id", f"{CORE}.prior_authorizations.id"],
            ondelete="CASCADE",
        ),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    authorization_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    procedure_code: Mapped[str] = mapped_column(Text, nullable=False)
    units_approved: Mapped[int | None] = mapped_column(Integer)


class DenialRecord(Base):
    """One adjustment/denial reason reported by the payer for a claim (optionally a line)."""

    __tablename__ = "denial_records"
    __table_args__ = (
        enum_check("group_code", GroupCode),
        CheckConstraint("denied_amount >= 0", name="denied_amount_non_negative"),
        ForeignKeyConstraint(
            ["tenant_id", "claim_id"],
            [f"{CORE}.claims.tenant_id", f"{CORE}.claims.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "claim_line_id"],
            [f"{CORE}.claim_line_items.tenant_id", f"{CORE}.claim_line_items.id"],
        ),
        {"schema": CORE},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    claim_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    claim_line_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType)
    group_code: Mapped[str] = mapped_column(Text, nullable=False)
    carc_code: Mapped[str] = mapped_column(
        Text, ForeignKey(f"{CORE}.carc_codes.code"), nullable=False, index=True
    )
    rarc_code: Mapped[str | None] = mapped_column(Text, ForeignKey(f"{CORE}.rarc_codes.code"))
    denial_date: Mapped[date] = mapped_column(Date, nullable=False)
    denied_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payer_claim_control_number: Mapped[str] = mapped_column(Text, nullable=False)
