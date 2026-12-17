"""Synthetic domain catalogue: the single source of truth for claims AND policy documents.

Both the relational generator and the policy-document generator read these rules, which is what
keeps generated claims logically consistent with the synthetic payer policies.

Licensing (ADR-015): payer names and every policy rule are fictional. CPT codes appear as code
numbers with SYNTHETIC descriptors (no AMA text). CARC/RARC descriptions are SYNTHETIC
paraphrases, not official X12 text. ICD-10-CM and HCPCS Level II codes are public domain.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Final

from denial_agent.domain.enums import (
    CodeSystem,
    DenialCategory,
    GroupCode,
    PayerType,
    PlanType,
    PolicyTopic,
    RarcType,
    RoleName,
    Scenario,
)

GENERATOR_VERSION: Final = "1.0.0"
NAMESPACE: Final = uuid.UUID("6f1d7c2e-3b8a-4f55-9a5e-1d2c3b4a5f60")
SYNTHETIC_DISCLAIMER: Final = (
    "SYNTHETIC DOCUMENT - FOR SOFTWARE TESTING ONLY. This is not a real payer policy and must "
    "not be used for any healthcare, billing, or coverage decision."
)

# All generated dates fall on or before this reference date (no wall-clock dependence).
REFERENCE_DATE: Final = date(2026, 10, 1)
SERVICE_WINDOW: Final = (date(2024, 7, 1), date(2026, 6, 30))
POLICY_EPOCH: Final = date(2024, 1, 1)


def stable_uuid(kind: str, key: str) -> uuid.UUID:
    """Deterministic UUID for reference entities (identical across dataset sizes and runs)."""
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


# --------------------------------------------------------------------------- tenants & users
@dataclass(frozen=True)
class TenantSpec:
    code: str
    name: str
    domain: str


TENANTS: Final = (
    TenantSpec("TEN-RBP", "Riverside Billing Partners (SYNTHETIC)", "rbp.synthetic.test"),
    TenantSpec("TEN-SPG", "Summit Physicians Group (SYNTHETIC)", "spg.synthetic.test"),
    TenantSpec("TEN-LOA", "Lakeside Orthopedic Associates (SYNTHETIC)", "loa.synthetic.test"),
)

ROLE_DESCRIPTIONS: Final = {
    RoleName.ANALYST: "Create and view investigations for own tenant; submit feedback.",
    RoleName.REVIEWER: "Analyst permissions plus approve, reject, or request more information.",
    RoleName.AUDITOR: "Read-only access to investigations, traces and audit logs (own tenant).",
    RoleName.INGEST_ADMIN: "Ingest, delete and re-index policy documents.",
    RoleName.EVAL_RUNNER: "Run evaluations and view evaluation reports.",
    RoleName.PLATFORM_ADMIN: "Platform administration (read-only cross-tenant operations).",
}

# (local part, display name, roles). Every tenant gets these users.
TENANT_USERS: Final = (
    ("analyst", "Claims Analyst", (RoleName.ANALYST,)),
    ("reviewer", "Denial Reviewer", (RoleName.REVIEWER, RoleName.ANALYST)),
    ("auditor", "Compliance Auditor", (RoleName.AUDITOR,)),
    ("evaluator", "Evaluation Engineer", (RoleName.EVAL_RUNNER,)),
)
PLATFORM_ADMIN: Final = (
    "admin",
    "Platform Administrator",
    (RoleName.PLATFORM_ADMIN, RoleName.INGEST_ADMIN),
)


# --------------------------------------------------------------------------- payers & plans
@dataclass(frozen=True)
class PayerSpec:
    code: str
    short: str
    name: str
    payer_type: PayerType
    timely_filing_days: int
    corrected_claim_days: int
    appeal_days: int
    plans: tuple[tuple[str, str, PlanType], ...]


PAYERS: Final = (
    PayerSpec(
        "PYR-NRH",
        "NRH",
        "Northridge Health Plan (SYNTHETIC)",
        PayerType.COMMERCIAL,
        90,
        180,
        180,
        (
            ("NRH-PPO-GOLD", "Northridge Gold PPO", PlanType.PPO),
            ("NRH-HMO-SILVER", "Northridge Silver HMO", PlanType.HMO),
        ),
    ),
    PayerSpec(
        "PYR-LKM",
        "LKM",
        "Lakemont Mutual Insurance (SYNTHETIC)",
        PayerType.COMMERCIAL,
        180,
        365,
        180,
        (
            ("LKM-PPO-PLUS", "Lakemont PPO Plus", PlanType.PPO),
            ("LKM-EPO-CORE", "Lakemont Core EPO", PlanType.EPO),
        ),
    ),
    PayerSpec(
        "PYR-EVG",
        "EVG",
        "Evergreen Senior Advantage (SYNTHETIC)",
        PayerType.MEDICARE_ADVANTAGE,
        365,
        365,
        120,
        (
            ("EVG-MA-HMO", "Evergreen Advantage HMO", PlanType.HMO),
            ("EVG-MA-PPO", "Evergreen Advantage PPO", PlanType.PPO),
        ),
    ),
    PayerSpec(
        "PYR-PNC",
        "PNC",
        "Pinecrest Community Medicaid (SYNTHETIC)",
        PayerType.MEDICAID_MANAGED,
        120,
        180,
        90,
        (("PNC-MCD-STD", "Pinecrest Medicaid Standard", PlanType.HMO),),
    ),
    PayerSpec(
        "PYR-TDW",
        "TDW",
        "Tidewater Alliance Health (SYNTHETIC)",
        PayerType.COMMERCIAL,
        90,
        120,
        180,
        (
            ("TDW-POS-SELECT", "Tidewater Select POS", PlanType.POS),
            ("TDW-PPO-OPEN", "Tidewater Open PPO", PlanType.PPO),
        ),
    ),
)
PAYERS_BY_CODE: Final = {p.code: p for p in PAYERS}


# --------------------------------------------------------------------------- clinical codes
ICD10: Final = {
    "I10": "Essential (primary) hypertension",
    "E11.9": "Type 2 diabetes mellitus without complications",
    "N18.3": "Chronic kidney disease, stage 3",
    "D64.9": "Anemia, unspecified",
    "R53.83": "Other fatigue",
    "R51.9": "Headache, unspecified",
    "R42": "Dizziness and giddiness",
    "G40.909": "Epilepsy, unspecified, not intractable, without status epilepticus",
    "G35": "Multiple sclerosis",
    "C71.9": "Malignant neoplasm of brain, unspecified",
    "M54.50": "Low back pain, unspecified",
    "M54.16": "Radiculopathy, lumbar region",
    "M51.26": "Other intervertebral disc displacement, lumbar region",
    "M48.061": "Spinal stenosis, lumbar region without neurogenic claudication",
    "M25.561": "Pain in right knee",
    "S83.241A": "Other tear of medial meniscus, current injury, right knee, initial encounter",
    "M17.11": "Unilateral primary osteoarthritis, right knee",
    "M17.12": "Unilateral primary osteoarthritis, left knee",
    "K21.9": "Gastro-esophageal reflux disease without esophagitis",
    "R13.10": "Dysphagia, unspecified",
    "K25.9": "Gastric ulcer, unspecified",
    "K92.1": "Melena",
    "R19.5": "Other fecal abnormalities",
    "K57.30": "Diverticulosis of large intestine without perforation or abscess without bleeding",
    "I50.9": "Heart failure, unspecified",
    "I35.0": "Nonrheumatic aortic (valve) stenosis",
    "R06.02": "Shortness of breath",
    "R01.1": "Cardiac murmur, unspecified",
    "F32.9": "Major depressive disorder, single episode, unspecified",
    "F41.1": "Generalized anxiety disorder",
    "F43.10": "Post-traumatic stress disorder, unspecified",
    "G47.33": "Obstructive sleep apnea (adult) (pediatric)",
    "M72.2": "Plantar fascial fibromatosis",
    "M21.41": "Flat foot [pes planus] (acquired), right foot",
    "L90.5": "Scar conditions and fibrosis of skin",
    "L70.0": "Acne vulgaris",
    "M77.10": "Lateral epicondylitis, unspecified elbow",
    "J02.9": "Acute pharyngitis, unspecified",
    "H10.9": "Unspecified conjunctivitis",
    "L30.9": "Dermatitis, unspecified",
    "B35.1": "Tinea unguium",
    "H66.90": "Otitis media, unspecified, unspecified ear",
}
# Diagnoses clinically unrelated to any imaging/surgical procedure (for dx/px mismatch cases).
UNRELATED_DX: Final = ("J02.9", "H10.9", "L30.9", "B35.1", "H66.90")


@dataclass(frozen=True)
class ProcedureSpec:
    code: str
    system: CodeSystem
    description: str  # SYNTHETIC descriptor
    base_price: Decimal
    specialty: str
    related_dx: tuple[str, ...]
    covered_indications: tuple[str, ...] = ()  # non-empty => medical necessity policy applies
    required_docs: tuple[str, ...] = ()
    max_units: int = 1
    ancillary: bool = False  # simple add-on line (no auth / docs / MN)


PROCEDURES: Final = (
    ProcedureSpec(
        "99213",
        CodeSystem.CPT,
        "Office visit, established patient, low complexity (synthetic descriptor)",
        Decimal("120"),
        "family_medicine",
        ("I10", "E11.9", "M54.50", "R51.9", "K21.9", "F41.1", "M25.561"),
        ancillary=True,
    ),
    ProcedureSpec(
        "99214",
        CodeSystem.CPT,
        "Office visit, established patient, moderate complexity (synthetic descriptor)",
        Decimal("180"),
        "family_medicine",
        ("I10", "E11.9", "I50.9", "M17.11", "G47.33", "F32.9"),
        ancillary=True,
    ),
    ProcedureSpec(
        "80053",
        CodeSystem.CPT,
        "Comprehensive metabolic laboratory panel (synthetic descriptor)",
        Decimal("45"),
        "laboratory",
        ("E11.9", "I10", "N18.3"),
        ancillary=True,
    ),
    ProcedureSpec(
        "85025",
        CodeSystem.CPT,
        "Complete blood count with differential (synthetic descriptor)",
        Decimal("28"),
        "laboratory",
        ("D64.9", "R53.83", "I10"),
        ancillary=True,
    ),
    ProcedureSpec(
        "70553",
        CodeSystem.CPT,
        "MRI brain without and with contrast (synthetic descriptor)",
        Decimal("1450"),
        "radiology",
        ("G40.909", "G35", "C71.9", "R51.9", "R42"),
        covered_indications=("G40.909", "G35", "C71.9"),
        required_docs=("physician_order",),
    ),
    ProcedureSpec(
        "72148",
        CodeSystem.CPT,
        "MRI lumbar spine without contrast (synthetic descriptor)",
        Decimal("1100"),
        "radiology",
        ("M54.16", "M51.26", "M48.061", "M54.50"),
        covered_indications=("M54.16", "M51.26", "M48.061"),
        required_docs=("physician_order",),
    ),
    ProcedureSpec(
        "73721",
        CodeSystem.CPT,
        "MRI lower extremity joint without contrast (synthetic descriptor)",
        Decimal("950"),
        "radiology",
        ("S83.241A", "M17.11", "M25.561"),
        covered_indications=("S83.241A", "M17.11"),
    ),
    ProcedureSpec(
        "29881",
        CodeSystem.CPT,
        "Knee arthroscopy with meniscectomy (synthetic descriptor)",
        Decimal("4200"),
        "orthopedics",
        ("S83.241A",),
        required_docs=("operative_report",),
    ),
    ProcedureSpec(
        "27447",
        CodeSystem.CPT,
        "Total knee arthroplasty (synthetic descriptor)",
        Decimal("18500"),
        "orthopedics",
        ("M17.11", "M17.12", "M25.561"),
        covered_indications=("M17.11", "M17.12"),
        required_docs=("operative_report", "imaging_report", "conservative_therapy_notes"),
    ),
    ProcedureSpec(
        "43239",
        CodeSystem.CPT,
        "Upper GI endoscopy with biopsy (synthetic descriptor)",
        Decimal("1350"),
        "gastroenterology",
        ("K21.9", "R13.10", "K25.9"),
        required_docs=("pathology_report",),
    ),
    ProcedureSpec(
        "45378",
        CodeSystem.CPT,
        "Diagnostic colonoscopy (synthetic descriptor)",
        Decimal("1600"),
        "gastroenterology",
        ("K92.1", "R19.5", "K57.30"),
    ),
    ProcedureSpec(
        "93306",
        CodeSystem.CPT,
        "Transthoracic echocardiography, complete (synthetic descriptor)",
        Decimal("1200"),
        "cardiology",
        ("I50.9", "I35.0", "R01.1", "R06.02"),
        covered_indications=("I50.9", "I35.0", "R01.1"),
    ),
    ProcedureSpec(
        "97110",
        CodeSystem.CPT,
        "Therapeutic exercise, each 15 minutes (synthetic descriptor)",
        Decimal("55"),
        "physical_therapy",
        ("M54.50", "M25.561", "M17.11"),
        max_units=4,
        ancillary=True,
    ),
    ProcedureSpec(
        "90837",
        CodeSystem.CPT,
        "Psychotherapy, 60 minutes (synthetic descriptor)",
        Decimal("210"),
        "behavioral_health",
        ("F32.9", "F41.1", "F43.10"),
    ),
    ProcedureSpec(
        "E0601",
        CodeSystem.HCPCS,
        "Continuous positive airway pressure device",
        Decimal("1900"),
        "durable_medical_equipment",
        ("G47.33",),
        covered_indications=("G47.33",),
        required_docs=("sleep_study_report",),
    ),
    ProcedureSpec(
        "L3000",
        CodeSystem.HCPCS,
        "Foot insert, removable, molded to patient model",
        Decimal("420"),
        "durable_medical_equipment",
        ("M72.2", "M21.41"),
    ),
    ProcedureSpec(
        "15780",
        CodeSystem.CPT,
        "Dermabrasion, total face (synthetic descriptor)",
        Decimal("2600"),
        "dermatology",
        ("L90.5", "L70.0"),
    ),
    ProcedureSpec(
        "0232T",
        CodeSystem.CPT,
        "Platelet-rich plasma injection (synthetic descriptor)",
        Decimal("1100"),
        "orthopedics",
        ("M77.10", "M17.11"),
    ),
)
PROCEDURES_BY_CODE: Final = {p.code: p for p in PROCEDURES}

SPECIALTIES: Final = tuple(sorted({p.specialty for p in PROCEDURES}))


# --------------------------------------------------------------------------- versioned rules
@dataclass(frozen=True)
class RuleVersion:
    """A dated rule set. `expiration` is exclusive; None = open-ended."""

    label: str
    effective: date
    expiration: date | None
    codes: frozenset[str]
    indications: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def applies_on(self, day: date) -> bool:
        return self.effective <= day and (self.expiration is None or day < self.expiration)


_BASE_AUTH = frozenset({"70553", "72148", "73721", "27447", "29881", "E0601"})

AUTH_RULES: Final[dict[str, tuple[RuleVersion, ...]]] = {
    "PYR-NRH": (
        RuleVersion("v1", date(2024, 1, 1), date(2025, 7, 1), _BASE_AUTH),
        RuleVersion("v2", date(2025, 7, 1), None, _BASE_AUTH | {"93306"}),
    ),
    "PYR-LKM": (
        RuleVersion(
            "v1",
            date(2024, 1, 1),
            None,
            frozenset({"70553", "72148", "27447", "29881", "43239", "E0601"}),
        ),
    ),
    "PYR-EVG": (
        RuleVersion(
            "v1", date(2024, 1, 1), date(2025, 1, 1), frozenset({"27447", "E0601", "70553"})
        ),
        RuleVersion(
            "v2",
            date(2025, 1, 1),
            date(2026, 1, 1),
            frozenset({"27447", "E0601", "70553", "72148"}),
        ),
        RuleVersion(
            "v3", date(2026, 1, 1), None, frozenset({"27447", "E0601", "70553", "72148", "73721"})
        ),
    ),
    "PYR-PNC": (RuleVersion("v1", date(2024, 1, 1), None, _BASE_AUTH | {"93306", "45378"}),),
    "PYR-TDW": (RuleVersion("v1", date(2024, 1, 1), None, _BASE_AUTH),),
}

_ALWAYS_EXCLUDED = frozenset({"15780", "0232T"})
EXCLUSION_RULES: Final[dict[str, tuple[RuleVersion, ...]]] = {
    "PYR-NRH": (RuleVersion("v1", date(2024, 1, 1), None, _ALWAYS_EXCLUDED),),
    "PYR-LKM": (RuleVersion("v1", date(2024, 1, 1), None, _ALWAYS_EXCLUDED | {"L3000"}),),
    "PYR-EVG": (
        RuleVersion("v1", date(2024, 1, 1), date(2025, 7, 1), _ALWAYS_EXCLUDED | {"L3000"}),
        RuleVersion("v2", date(2025, 7, 1), None, _ALWAYS_EXCLUDED),
    ),
    "PYR-PNC": (RuleVersion("v1", date(2024, 1, 1), None, _ALWAYS_EXCLUDED),),
    "PYR-TDW": (RuleVersion("v1", date(2024, 1, 1), None, _ALWAYS_EXCLUDED | {"L3000"}),),
}

_BASE_INDICATIONS = {p.code: p.covered_indications for p in PROCEDURES if p.covered_indications}
MEDICAL_NECESSITY_RULES: Final[dict[str, tuple[RuleVersion, ...]]] = {
    code: (
        RuleVersion(
            "v1", date(2024, 1, 1), None, frozenset(_BASE_INDICATIONS), dict(_BASE_INDICATIONS)
        ),
    )
    for code in ("PYR-NRH", "PYR-EVG", "PYR-PNC", "PYR-TDW")
}
MEDICAL_NECESSITY_RULES["PYR-LKM"] = (
    RuleVersion(
        "v1",
        date(2024, 1, 1),
        date(2025, 10, 1),
        frozenset(_BASE_INDICATIONS),
        dict(_BASE_INDICATIONS),
    ),
    RuleVersion(
        "v2",
        date(2025, 10, 1),
        None,
        frozenset(_BASE_INDICATIONS),
        {**_BASE_INDICATIONS, "93306": (*_BASE_INDICATIONS["93306"], "R06.02")},
    ),
)


def _rule_on(rules: tuple[RuleVersion, ...], day: date) -> RuleVersion:
    for rule in rules:
        if rule.applies_on(day):
            return rule
    raise LookupError(f"no rule version applies on {day}")


def auth_required(payer_code: str, code: str, day: date) -> bool:
    return code in _rule_on(AUTH_RULES[payer_code], day).codes


def is_excluded(payer_code: str, code: str, day: date) -> bool:
    return code in _rule_on(EXCLUSION_RULES[payer_code], day).codes


def covered_indications(payer_code: str, code: str, day: date) -> tuple[str, ...]:
    return _rule_on(MEDICAL_NECESSITY_RULES[payer_code], day).indications.get(code, ())


def required_documents(code: str) -> tuple[str, ...]:
    return PROCEDURES_BY_CODE[code].required_docs


# --------------------------------------------------------------------------- policies
TOPIC_ABBREVIATIONS: Final = {
    PolicyTopic.PRIOR_AUTHORIZATION: "PA",
    PolicyTopic.ELIGIBILITY: "ELIG",
    PolicyTopic.COVERAGE_EXCLUSIONS: "EXCL",
    PolicyTopic.MEDICAL_NECESSITY: "MN",
    PolicyTopic.TIMELY_FILING: "TF",
    PolicyTopic.DUPLICATE_CLAIMS: "DUP",
    PolicyTopic.DOCUMENTATION: "DOC",
    PolicyTopic.BILLING_CODING: "BC",
    PolicyTopic.COORDINATION_OF_BENEFITS: "COB",
    PolicyTopic.APPEALS: "APL",
}
TOPIC_TITLES: Final = {
    PolicyTopic.PRIOR_AUTHORIZATION: "Prior Authorization Requirements",
    PolicyTopic.ELIGIBILITY: "Member Eligibility Verification",
    PolicyTopic.COVERAGE_EXCLUSIONS: "Coverage Exclusions",
    PolicyTopic.MEDICAL_NECESSITY: "Medical Necessity Criteria for Advanced Services",
    PolicyTopic.TIMELY_FILING: "Timely Filing Limits",
    PolicyTopic.DUPLICATE_CLAIMS: "Duplicate Claim Handling",
    PolicyTopic.DOCUMENTATION: "Claim Documentation Requirements",
    PolicyTopic.BILLING_CODING: "Billing and Coding Guidelines",
    PolicyTopic.COORDINATION_OF_BENEFITS: "Coordination of Benefits",
    PolicyTopic.APPEALS: "Appeals and Corrected Claims",
}


def policy_code(payer_code: str, topic: PolicyTopic) -> str:
    return f"POL-{PAYERS_BY_CODE[payer_code].short}-{TOPIC_ABBREVIATIONS[topic]}-001"


def policy_versions(payer_code: str, topic: PolicyTopic) -> tuple[RuleVersion, ...]:
    """Version windows for a policy. Rule-driven topics follow their rule versions."""
    if topic is PolicyTopic.PRIOR_AUTHORIZATION:
        return AUTH_RULES[payer_code]
    if topic is PolicyTopic.COVERAGE_EXCLUSIONS:
        return EXCLUSION_RULES[payer_code]
    if topic is PolicyTopic.MEDICAL_NECESSITY:
        return MEDICAL_NECESSITY_RULES[payer_code]
    if topic is PolicyTopic.DOCUMENTATION and payer_code == "PYR-NRH":
        # Documentation policy re-issued with clarified wording (same requirements).
        return (
            RuleVersion("v1", date(2024, 1, 1), date(2025, 4, 1), frozenset()),
            RuleVersion("v2", date(2025, 4, 1), None, frozenset()),
        )
    return (RuleVersion("v1", POLICY_EPOCH, None, frozenset()),)


def applicable_policy_version(payer_code: str, topic: PolicyTopic, day: date) -> str:
    return _rule_on(policy_versions(payer_code, topic), day).label


@dataclass(frozen=True)
class PlantedConflict:
    code: str
    payer_code: str
    topic_a: PolicyTopic
    topic_b: PolicyTopic
    service_codes: tuple[str, ...]
    statement_b: str  # the contradicting sentence inserted into policy B
    description: str


PLANTED_CONFLICTS: Final = (
    PlantedConflict(
        "CONFLICT-TDW-73721-AUTH",
        "PYR-TDW",
        PolicyTopic.PRIOR_AUTHORIZATION,
        PolicyTopic.MEDICAL_NECESSITY,
        ("73721",),
        "Prior authorization is not required for service code 73721 when the study is ordered "
        "by an in-network orthopedic specialist.",
        "Prior authorization policy lists 73721 as requiring authorization; the medical "
        "necessity policy states authorization is not required for 73721.",
    ),
    PlantedConflict(
        "CONFLICT-LKM-29881-OPNOTE",
        "PYR-LKM",
        PolicyTopic.DOCUMENTATION,
        PolicyTopic.BILLING_CODING,
        ("29881",),
        "Operative reports for service code 29881 should not be attached to the initial claim; "
        "they are requested only during post-payment review.",
        "Documentation policy requires an operative report with the claim for 29881; the "
        "billing and coding guideline says not to attach it.",
    ),
    PlantedConflict(
        "CONFLICT-NRH-TF-WINDOW",
        "PYR-NRH",
        PolicyTopic.TIMELY_FILING,
        PolicyTopic.APPEALS,
        (),
        "Original claims must be received within 120 days of the date of service.",
        "Timely filing policy sets a 90-day limit; the appeals policy repeats a stale 120-day "
        "limit.",
    ),
)


# --------------------------------------------------------------------------- denial codes
CARC_CODES: Final = {
    "11": "The diagnosis is inconsistent with the procedure billed.",
    "15": "The authorization number is missing, invalid, or does not apply to the billed services.",
    "16": "The claim or service lacks information or has billing errors needed for adjudication.",
    "18": "The claim or service is an exact duplicate of one already received.",
    "22": "This care may be covered by another payer under coordination of benefits.",
    "27": "The expenses were incurred after the patient's coverage terminated.",
    "29": "The time limit for filing the claim has expired.",
    "50": "The service is not covered because the payer does not consider it medically necessary.",
    "62": "Payment denied or reduced because precertification or authorization was absent or exceeded.",
    "96": "The charge is for a non-covered service.",
    "177": "The patient has not met the eligibility requirements for this service.",
    "197": "Precertification, notification, or authorization was not obtained.",
    "204": "The service is not covered under the patient's current benefit plan.",
    "252": "An attachment or other documentation is required to adjudicate the claim.",
}
RARC_CODES: Final = {
    "M127": ("Patient medical record for this service is missing.", RarcType.SUPPLEMENTAL),
    "N30": ("The patient is not eligible for this service.", RarcType.SUPPLEMENTAL),
    "N54": (
        "Claim information does not match the authorized or pre-certified services.",
        RarcType.SUPPLEMENTAL,
    ),
    "N115": (
        "The decision was based on a payer coverage determination; consult the policy.",
        RarcType.ALERT,
    ),
    "N130": (
        "Consult the plan benefit documents for restrictions on this service.",
        RarcType.ALERT,
    ),
    "MA04": (
        "Secondary payment requires the identity of, and payment from, the primary payer.",
        RarcType.SUPPLEMENTAL,
    ),
    "N706": ("Documentation is missing.", RarcType.SUPPLEMENTAL),
}

C = DenialCategory
# (carc, rarc | None, category, priority). Several codes are deliberately ambiguous.
DENIAL_CODE_MAPPINGS: Final = (
    ("197", None, C.PRIOR_AUTH_MISSING, 1),
    ("15", None, C.PRIOR_AUTH_INVALID_NUMBER, 1),
    ("15", None, C.PRIOR_AUTH_EXPIRED, 2),
    ("15", "N54", C.PRIOR_AUTH_SERVICE_MISMATCH, 1),
    ("62", None, C.PRIOR_AUTH_SERVICE_MISMATCH, 1),
    ("62", None, C.PRIOR_AUTH_EXPIRED, 2),
    ("62", None, C.PRIOR_AUTH_MISSING, 3),
    ("62", "N54", C.PRIOR_AUTH_SERVICE_MISMATCH, 1),
    ("177", None, C.ELIGIBILITY_INACTIVE, 1),
    ("177", "N30", C.ELIGIBILITY_INACTIVE, 1),
    ("27", None, C.COVERAGE_EXPIRED, 1),
    ("27", None, C.ELIGIBILITY_INACTIVE, 2),
    ("18", None, C.DUPLICATE_SUBMISSION, 1),
    ("252", None, C.MISSING_DOCUMENTATION, 1),
    ("252", "M127", C.MISSING_DOCUMENTATION, 1),
    ("16", "M127", C.MISSING_DOCUMENTATION, 1),
    ("16", "N706", C.MISSING_DOCUMENTATION, 1),
    ("16", None, C.INSUFFICIENT_INFORMATION, 1),
    ("16", None, C.MISSING_DOCUMENTATION, 2),
    ("29", None, C.TIMELY_FILING, 1),
    ("11", None, C.DIAGNOSIS_PROCEDURE_MISMATCH, 1),
    ("50", None, C.MEDICAL_NECESSITY, 1),
    ("50", "N115", C.MEDICAL_NECESSITY, 1),
    ("96", None, C.COVERAGE_EXCLUSION, 1),
    ("96", "N130", C.COVERAGE_EXCLUSION, 1),
    ("204", None, C.COVERAGE_EXCLUSION, 1),
    ("22", None, C.COORDINATION_OF_BENEFITS, 1),
    ("22", "MA04", C.COORDINATION_OF_BENEFITS, 1),
)


# --------------------------------------------------------------------------- scenarios
S = Scenario


@dataclass(frozen=True)
class ScenarioSpec:
    scenario: Scenario
    weight: float  # share of DENIED claims
    categories: tuple[DenialCategory, ...]
    denial_options: tuple[tuple[GroupCode, str, str | None], ...]
    line_level: bool
    topics: tuple[PolicyTopic, ...]
    corrective_actions: tuple[str, ...]
    human_review_required: bool = False


SCENARIOS: Final = {
    S.MISSING_PRIOR_AUTH: ScenarioSpec(
        S.MISSING_PRIOR_AUTH,
        1.3,
        (C.PRIOR_AUTH_MISSING,),
        ((GroupCode.CO, "197", None),),
        True,
        (PolicyTopic.PRIOR_AUTHORIZATION,),
        ("request_retroactive_authorization_or_appeal",),
    ),
    S.INVALID_AUTH_NUMBER: ScenarioSpec(
        S.INVALID_AUTH_NUMBER,
        1.0,
        (C.PRIOR_AUTH_INVALID_NUMBER,),
        ((GroupCode.CO, "15", None),),
        True,
        (PolicyTopic.PRIOR_AUTHORIZATION,),
        ("correct_authorization_number_and_resubmit",),
    ),
    S.EXPIRED_AUTH: ScenarioSpec(
        S.EXPIRED_AUTH,
        0.9,
        (C.PRIOR_AUTH_EXPIRED,),
        ((GroupCode.CO, "15", None), (GroupCode.CO, "62", None)),
        True,
        (PolicyTopic.PRIOR_AUTHORIZATION,),
        ("request_authorization_extension_or_new_authorization",),
    ),
    S.AUTH_SERVICE_MISMATCH: ScenarioSpec(
        S.AUTH_SERVICE_MISMATCH,
        0.9,
        (C.PRIOR_AUTH_SERVICE_MISMATCH,),
        ((GroupCode.CO, "15", "N54"), (GroupCode.CO, "62", "N54")),
        True,
        (PolicyTopic.PRIOR_AUTHORIZATION,),
        ("request_authorization_update_for_billed_service",),
    ),
    S.INACTIVE_ELIGIBILITY: ScenarioSpec(
        S.INACTIVE_ELIGIBILITY,
        1.0,
        (C.ELIGIBILITY_INACTIVE,),
        ((GroupCode.CO, "177", None), (GroupCode.CO, "177", "N30")),
        False,
        (PolicyTopic.ELIGIBILITY,),
        ("verify_eligibility_and_bill_active_coverage_or_patient",),
    ),
    S.EXPIRED_COVERAGE: ScenarioSpec(
        S.EXPIRED_COVERAGE,
        1.0,
        (C.COVERAGE_EXPIRED,),
        ((GroupCode.CO, "27", None),),
        False,
        (PolicyTopic.ELIGIBILITY,),
        ("identify_current_coverage_and_rebill",),
    ),
    S.DUPLICATE_SUBMISSION: ScenarioSpec(
        S.DUPLICATE_SUBMISSION,
        1.0,
        (C.DUPLICATE_SUBMISSION,),
        ((GroupCode.OA, "18", None),),
        False,
        (PolicyTopic.DUPLICATE_CLAIMS,),
        ("no_resubmission_needed_original_claim_adjudicated",),
    ),
    S.MISSING_DOCUMENTATION: ScenarioSpec(
        S.MISSING_DOCUMENTATION,
        1.1,
        (C.MISSING_DOCUMENTATION,),
        ((GroupCode.CO, "252", "M127"), (GroupCode.CO, "16", "M127"), (GroupCode.CO, "252", None)),
        True,
        (PolicyTopic.DOCUMENTATION,),
        ("submit_required_documentation",),
    ),
    S.TIMELY_FILING: ScenarioSpec(
        S.TIMELY_FILING,
        1.0,
        (C.TIMELY_FILING,),
        ((GroupCode.CO, "29", None),),
        False,
        (PolicyTopic.TIMELY_FILING, PolicyTopic.APPEALS),
        ("appeal_with_proof_of_timely_filing_or_adjust_off",),
    ),
    S.DX_PX_MISMATCH: ScenarioSpec(
        S.DX_PX_MISMATCH,
        1.0,
        (C.DIAGNOSIS_PROCEDURE_MISMATCH,),
        ((GroupCode.CO, "11", None),),
        True,
        (PolicyTopic.BILLING_CODING,),
        ("correct_diagnosis_coding_and_submit_corrected_claim",),
    ),
    S.MEDICAL_NECESSITY: ScenarioSpec(
        S.MEDICAL_NECESSITY,
        1.0,
        (C.MEDICAL_NECESSITY,),
        ((GroupCode.CO, "50", None), (GroupCode.CO, "50", "N115")),
        True,
        (PolicyTopic.MEDICAL_NECESSITY, PolicyTopic.APPEALS),
        ("submit_medical_necessity_appeal_with_clinical_records",),
        human_review_required=True,
    ),
    S.COVERAGE_EXCLUSION: ScenarioSpec(
        S.COVERAGE_EXCLUSION,
        0.9,
        (C.COVERAGE_EXCLUSION,),
        ((GroupCode.CO, "96", "N130"), (GroupCode.CO, "204", None)),
        True,
        (PolicyTopic.COVERAGE_EXCLUSIONS,),
        ("bill_patient_if_waiver_on_file_or_adjust_off",),
    ),
    S.COORDINATION_OF_BENEFITS: ScenarioSpec(
        S.COORDINATION_OF_BENEFITS,
        0.9,
        (C.COORDINATION_OF_BENEFITS,),
        ((GroupCode.OA, "22", "MA04"), (GroupCode.OA, "22", None)),
        False,
        (PolicyTopic.COORDINATION_OF_BENEFITS,),
        ("bill_primary_payer_then_secondary_with_primary_eob",),
    ),
    S.MULTIPLE_DENIAL_REASONS: ScenarioSpec(
        S.MULTIPLE_DENIAL_REASONS, 0.8, (), (), False, (), (), human_review_required=True
    ),
    S.CONFLICTING_OR_INSUFFICIENT: ScenarioSpec(
        S.CONFLICTING_OR_INSUFFICIENT,
        0.9,
        (),
        (),
        False,
        (),
        ("escalate_for_manual_review",),
        human_review_required=True,
    ),
}

# Pairs combined in MULTIPLE_DENIAL_REASONS (first is line-level on line 1, second applied too).
MULTIPLE_COMBINATIONS: Final = (
    (S.MISSING_PRIOR_AUTH, S.TIMELY_FILING),
    (S.MISSING_DOCUMENTATION, S.DX_PX_MISMATCH),
    (S.EXPIRED_AUTH, S.MISSING_DOCUMENTATION),
    (S.MEDICAL_NECESSITY, S.TIMELY_FILING),
)
CONFLICT_VARIANTS: Final = (
    "eligibility_coverage_conflict",
    "policy_conflict",
    "generic_lacks_information",
)

DENIED_SHARE: Final = 0.55
SPLIT_SHARES: Final = {"dev": 0.55, "heldout": 0.25, "history": 0.20}
