"""Controlled vocabularies shared by persistence, synthetic data, services and the API.

Stored as TEXT columns guarded by CHECK constraints (not PostgreSQL ENUM types) so that
vocabularies can evolve with ordinary migrations.
"""

from enum import StrEnum


class RoleName(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    AUDITOR = "auditor"
    INGEST_ADMIN = "ingest_admin"
    EVAL_RUNNER = "eval_runner"
    PLATFORM_ADMIN = "platform_admin"


class PayerType(StrEnum):
    COMMERCIAL = "commercial"
    MEDICARE_ADVANTAGE = "medicare_advantage"
    MEDICAID_MANAGED = "medicaid_managed"


class PlanType(StrEnum):
    HMO = "HMO"
    PPO = "PPO"
    EPO = "EPO"
    POS = "POS"


class Sex(StrEnum):
    FEMALE = "F"
    MALE = "M"
    UNKNOWN = "U"


class ProviderType(StrEnum):
    INDIVIDUAL = "individual"
    ORGANIZATION = "organization"


class NetworkStatus(StrEnum):
    IN_NETWORK = "in_network"
    OUT_OF_NETWORK = "out_of_network"


class SubscriberRelationship(StrEnum):
    SELF = "self"
    SPOUSE = "spouse"
    CHILD = "child"
    OTHER = "other"


class EligibilityStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    TERMINATED = "terminated"
    PENDING = "pending"


class EligibilitySource(StrEnum):
    EDI_270_271 = "edi_270_271"
    PAYER_PORTAL = "payer_portal"
    PHONE = "phone"


class ClaimType(StrEnum):
    PROFESSIONAL = "professional"
    INSTITUTIONAL = "institutional"


class ClaimStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    DENIED = "denied"
    PARTIALLY_DENIED = "partially_denied"


class LineStatus(StrEnum):
    PAID = "paid"
    DENIED = "denied"
    PENDING = "pending"


class CodeSystem(StrEnum):
    CPT = "CPT"
    HCPCS = "HCPCS"


class FrequencyCode(StrEnum):
    """Claim frequency type code (subset)."""

    ORIGINAL = "1"
    REPLACEMENT = "7"
    VOID = "8"


class SubmissionStatus(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    ADJUDICATED = "adjudicated"


class StatusSource(StrEnum):
    SYSTEM = "system"
    CLEARINGHOUSE = "clearinghouse"
    PAYER = "payer"


class AuthorizationStatus(StrEnum):
    APPROVED = "approved"
    DENIED = "denied"
    PENDING = "pending"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class GroupCode(StrEnum):
    """Claim adjustment group codes."""

    CO = "CO"  # contractual obligation
    PR = "PR"  # patient responsibility
    OA = "OA"  # other adjustment
    PI = "PI"  # payer initiated
    CR = "CR"  # correction / reversal


class RarcType(StrEnum):
    SUPPLEMENTAL = "supplemental"
    ALERT = "alert"


class DenialCategory(StrEnum):
    PRIOR_AUTH_MISSING = "prior_auth_missing"
    PRIOR_AUTH_INVALID_NUMBER = "prior_auth_invalid_number"
    PRIOR_AUTH_EXPIRED = "prior_auth_expired"
    PRIOR_AUTH_SERVICE_MISMATCH = "prior_auth_service_mismatch"
    ELIGIBILITY_INACTIVE = "eligibility_inactive"
    COVERAGE_EXPIRED = "coverage_expired"
    DUPLICATE_SUBMISSION = "duplicate_submission"
    MISSING_DOCUMENTATION = "missing_documentation"
    TIMELY_FILING = "timely_filing"
    DIAGNOSIS_PROCEDURE_MISMATCH = "diagnosis_procedure_mismatch"
    MEDICAL_NECESSITY = "medical_necessity"
    COVERAGE_EXCLUSION = "coverage_exclusion"
    COORDINATION_OF_BENEFITS = "coordination_of_benefits"
    INSUFFICIENT_INFORMATION = "insufficient_information"


class PolicyTopic(StrEnum):
    PRIOR_AUTHORIZATION = "prior_authorization"
    ELIGIBILITY = "eligibility"
    COVERAGE_EXCLUSIONS = "coverage_exclusions"
    MEDICAL_NECESSITY = "medical_necessity"
    TIMELY_FILING = "timely_filing"
    DUPLICATE_CLAIMS = "duplicate_claims"
    DOCUMENTATION = "documentation"
    BILLING_CODING = "billing_coding"
    COORDINATION_OF_BENEFITS = "coordination_of_benefits"
    APPEALS = "appeals"


class PolicyVersionStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    RETIRED = "retired"


class DocumentFormat(StrEnum):
    PDF = "pdf"
    SCANNED_PDF = "scanned_pdf"
    MARKDOWN = "markdown"
    TXT = "txt"
    HTML = "html"
    CSV = "csv"


class IngestionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED_DUPLICATE = "skipped_duplicate"


class InvestigationOrigin(StrEnum):
    HISTORICAL_IMPORT = "historical_import"
    AGENT = "agent"


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_REVIEW = "awaiting_review"
    ESCALATED = "escalated"
    APPROVED = "approved"
    REJECTED = "rejected"
    INFO_REQUESTED = "info_requested"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EvidenceSufficiency(StrEnum):
    SUFFICIENT = "sufficient"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"


class FindingType(StrEnum):
    ROOT_CAUSE = "root_cause"
    ALTERNATIVE_CAUSE = "alternative_cause"
    FACT = "fact"
    MISSING_INFORMATION = "missing_information"
    RECOMMENDED_ACTION = "recommended_action"


class FindingStatus(StrEnum):
    CONFIRMED = "confirmed"
    INFERRED = "inferred"
    HYPOTHESIS = "hypothesis"
    MISSING = "missing"


class EvidenceType(StrEnum):
    CLAIM_RECORD = "claim_record"
    DENIAL_RECORD = "denial_record"
    ELIGIBILITY_RECORD = "eligibility_record"
    COVERAGE_RECORD = "coverage_record"
    AUTHORIZATION_RECORD = "authorization_record"
    SUBMISSION_RECORD = "submission_record"
    POLICY_SECTION = "policy_section"
    HISTORICAL_INVESTIGATION = "historical_investigation"


class ReviewTaskStatus(StrEnum):
    OPEN = "open"
    APPROVED = "approved"
    REJECTED = "rejected"
    INFO_REQUESTED = "info_requested"
    STALE = "stale"


class ReviewDecisionType(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_MORE_INFO = "request_more_info"


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    DENIED = "denied"
    ERROR = "error"


class Scenario(StrEnum):
    """Synthetic generation scenarios. Stored ONLY in the eval_truth schema."""

    APPROVED = "approved"
    MISSING_PRIOR_AUTH = "missing_prior_auth"
    INVALID_AUTH_NUMBER = "invalid_auth_number"
    EXPIRED_AUTH = "expired_auth"
    AUTH_SERVICE_MISMATCH = "auth_service_mismatch"
    INACTIVE_ELIGIBILITY = "inactive_eligibility"
    EXPIRED_COVERAGE = "expired_coverage"
    DUPLICATE_SUBMISSION = "duplicate_submission"
    MISSING_DOCUMENTATION = "missing_documentation"
    TIMELY_FILING = "timely_filing"
    DX_PX_MISMATCH = "dx_px_mismatch"
    MEDICAL_NECESSITY = "medical_necessity"
    COVERAGE_EXCLUSION = "coverage_exclusion"
    COORDINATION_OF_BENEFITS = "coordination_of_benefits"
    MULTIPLE_DENIAL_REASONS = "multiple_denial_reasons"
    CONFLICTING_OR_INSUFFICIENT = "conflicting_or_insufficient"


class ExpectedOutcome(StrEnum):
    NO_DENIAL = "no_denial"
    ROOT_CAUSE_IDENTIFIED = "root_cause_identified"
    ESCALATE_CONFLICTING_EVIDENCE = "escalate_conflicting_evidence"
    ESCALATE_INSUFFICIENT_EVIDENCE = "escalate_insufficient_evidence"


class EvalSplit(StrEnum):
    DEV = "dev"
    HELDOUT = "heldout"
    HISTORY = "history"  # claims whose reviewed investigations seed episodic memory
