"""Synthetic payer policy content, derived deterministically from the catalogue rules.

The same `PolicyContent` objects feed (a) policy.payer_policies / policy.policy_versions rows and
(b) the rendered documents (PDF, Markdown, TXT, HTML, CSV, scanned PDF). Content is plain ASCII so
every renderer (including PDF core fonts) reproduces it exactly.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date

from denial_agent.domain.enums import PolicyTopic
from denial_agent.synthetic import catalog as cat


@dataclass(frozen=True)
class Table:
    caption: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Section:
    number: str
    heading: str
    paragraphs: tuple[str, ...] = ()
    table: Table | None = None


@dataclass(frozen=True)
class PolicyContent:
    policy_code: str
    payer_code: str
    payer_name: str
    topic: PolicyTopic
    title: str
    version_label: str
    effective_date: date
    expiration_date: date | None
    supersedes: str | None
    service_codes: tuple[str, ...]
    summary: str
    sections: tuple[Section, ...]

    @property
    def document_title(self) -> str:
        return f"{self.payer_name} - {self.title}"

    def canonical_json(self) -> str:
        return json.dumps(asdict(self), default=str, sort_keys=True)

    def content_sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()

    def plain_text(self) -> str:
        """Canonical plain-text rendering (also used by TXT and scanned renderers)."""
        lines = [cat.SYNTHETIC_DISCLAIMER, "", self.document_title.upper(), ""]
        lines += [
            f"Policy ID: {self.policy_code}",
            f"Payer ID: {self.payer_code}",
            f"Version: {self.version_label}",
            f"Effective date: {self.effective_date.isoformat()}",
            f"Expiration date: {fmt_expiration(self.expiration_date)}",
        ]
        if self.supersedes:
            lines.append(f"Supersedes: {self.supersedes}")
        lines.append("")
        for section in self.sections:
            lines += [f"{section.number}. {section.heading}", ""]
            for paragraph in section.paragraphs:
                lines += [paragraph, ""]
            if section.table:
                lines.append(f"Table: {section.table.caption}")
                lines.append(" | ".join(section.table.columns))
                lines += [" | ".join(row) for row in section.table.rows]
                lines.append("")
        lines.append(cat.SYNTHETIC_DISCLAIMER)
        return "\n".join(lines)


def fmt_expiration(value: date | None) -> str:
    return value.isoformat() if value else "None (open-ended)"


def _proc(code: str) -> cat.ProcedureSpec:
    return cat.PROCEDURES_BY_CODE[code]


def _common_head(payer: cat.PayerSpec, topic: PolicyTopic, title: str) -> list[Section]:
    return [
        Section(
            "1",
            "Purpose",
            (
                f"This synthetic policy describes how {payer.name} applies {title.lower()} to "
                "professional and institutional claims. It exists only to test claim denial "
                "investigation software.",
            ),
        ),
        Section(
            "2",
            "Scope",
            (
                f"Applies to all {payer.name} plans for dates of service within the effective "
                "period stated above. Earlier dates of service are governed by the version of this "
                "policy that was effective on the date of service.",
            ),
        ),
    ]


def _requirements(  # noqa: PLR0911, PLR0912 - one branch per policy topic
    payer: cat.PayerSpec, topic: PolicyTopic, rule: cat.RuleVersion
) -> tuple[list[Section], tuple[str, ...]]:
    """Topic-specific sections 3-5 and the service codes the version applies to."""
    p = payer.code
    if topic is PolicyTopic.PRIOR_AUTHORIZATION:
        codes = tuple(sorted(rule.codes))
        table = Table(
            "Services requiring prior authorization",
            ("Service code", "Code system", "Synthetic description", "Authorization"),
            tuple((c, _proc(c).system.value, _proc(c).description, "Required") for c in codes),
        )
        return [
            Section(
                "3",
                "Requirements",
                (
                    "Prior authorization must be approved before the date of service for every "
                    "service listed in the table below. The approved authorization number must be "
                    "reported on the claim exactly as issued (format AUTH-<payer>-<8 digits>).",
                    "An authorization is valid only for the approved service codes and only for "
                    "dates of service between its valid-from and valid-to dates, inclusive.",
                ),
                table,
            ),
            Section(
                "4",
                "Exceptions",
                (
                    "Emergency services do not require prior authorization. Retroactive "
                    "authorization may be requested within 14 calendar days of an urgent service.",
                ),
            ),
            Section(
                "5",
                "Denial Codes",
                (
                    "Claims without a valid authorization are denied with CARC 197 (authorization "
                    "absent) or CARC 15 (authorization number invalid or not applicable). Services "
                    "outside the authorized codes or dates may be denied with CARC 62 "
                    "and RARC N54.",
                ),
            ),
        ], codes
    if topic is PolicyTopic.ELIGIBILITY:
        table = Table(
            "Eligibility statuses",
            ("Status", "Meaning", "Claim outcome"),
            (
                ("active", "Member enrolled and premiums current", "Eligible"),
                ("inactive", "Coverage suspended (e.g. premium delinquency)", "Denied, CARC 177"),
                ("terminated", "Coverage ended before the date of service", "Denied, CARC 27"),
            ),
        )
        return [
            Section(
                "3",
                "Requirements",
                (
                    "Providers must verify member eligibility on or before each date of service "
                    "using an electronic eligibility inquiry or the payer portal.",
                    "Services rendered after coverage termination are the responsibility of the "
                    "member unless other coverage applies.",
                ),
                table,
            ),
            Section(
                "4",
                "Exceptions",
                (
                    "Retroactive enrollment changes received within 60 days may reverse an "
                    "eligibility denial upon resubmission.",
                ),
            ),
        ], ()
    if topic is PolicyTopic.COVERAGE_EXCLUSIONS:
        codes = tuple(sorted(rule.codes))
        reasons = {
            "15780": "Cosmetic procedure",
            "0232T": "Experimental or investigational",
            "L3000": "Benefit exclusion (orthotics)",
        }
        table = Table(
            "Excluded services",
            ("Service code", "Synthetic description", "Exclusion reason"),
            tuple((c, _proc(c).description, reasons.get(c, "Benefit exclusion")) for c in codes),
        )
        return [
            Section(
                "3",
                "Excluded Services",
                (
                    "The services below are excluded from coverage and are denied with CARC 96 "
                    "(RARC N130) or CARC 204 regardless of medical necessity documentation.",
                ),
                table,
            ),
            Section(
                "4",
                "Exceptions",
                (
                    "A member may agree in writing, before the service, to pay for an excluded "
                    "service. The signed waiver must be retained by the provider.",
                ),
            ),
        ], codes
    if topic is PolicyTopic.MEDICAL_NECESSITY:
        rows = tuple(
            (
                c,
                ", ".join(rule.indications[c]),
                ", ".join(_proc(c).required_docs) or "Clinical notes on request",
            )
            for c in sorted(rule.indications)
        )
        table = Table(
            "Covered indications (ICD-10-CM)",
            ("Service code", "Covered primary diagnoses", "Supporting documentation"),
            rows,
        )
        exceptions = [
            "Services billed with a primary diagnosis that is not a covered indication "
            "are denied with CARC 50 and may be appealed with clinical records."
        ]
        for conflict in cat.PLANTED_CONFLICTS:
            if conflict.payer_code == p and conflict.topic_b is topic:
                exceptions.append(conflict.statement_b)
        return [
            Section(
                "3",
                "Criteria",
                (
                    "The services below are considered medically necessary only when billed with "
                    "one of the listed primary diagnoses.",
                ),
                table,
            ),
            Section("4", "Exceptions", tuple(exceptions)),
        ], tuple(sorted(rule.indications))
    if topic is PolicyTopic.TIMELY_FILING:
        table = Table(
            "Filing limits",
            ("Submission type", "Limit (days)", "Measured from"),
            (
                ("Original claim", str(payer.timely_filing_days), "Date of service"),
                (
                    "Corrected or replacement claim",
                    str(payer.corrected_claim_days),
                    "Date of service",
                ),
                ("Appeal", str(payer.appeal_days), "Date of denial"),
            ),
        )
        return [
            Section(
                "3",
                "Requirements",
                (
                    f"Original claims must be received within {payer.timely_filing_days} days "
                    "of the date of service. Claims received later are denied with CARC 29.",
                ),
                table,
            ),
            Section(
                "4",
                "Exceptions",
                (
                    "Proof of timely filing (a clearinghouse acceptance report dated within "
                    "the limit) overturns a timely filing denial on appeal.",
                ),
            ),
        ], ()
    if topic is PolicyTopic.DUPLICATE_CLAIMS:
        table = Table(
            "Duplicate criteria",
            ("Field", "Must match"),
            (
                ("Member", "Yes"),
                ("Rendering provider", "Yes"),
                ("Date of service", "Yes"),
                ("Procedure code", "Yes"),
                ("Billed amount", "Yes"),
            ),
        )
        return [
            Section(
                "3",
                "Requirements",
                (
                    "A claim matching a previously received claim on all fields below is denied as "
                    "a duplicate with CARC 18. Corrections must be sent as replacement claims "
                    "(frequency code 7), not as new original claims.",
                ),
                table,
            ),
        ], ()
    if topic is PolicyTopic.DOCUMENTATION:
        coded = [c for c in cat.PROCEDURES if c.required_docs]
        table = Table(
            "Required attachments",
            ("Service code", "Required documents"),
            tuple((c.code, ", ".join(c.required_docs)) for c in coded),
        )
        paragraphs = [
            "Claims for the services below must include the listed documents. Claims "
            "without them are denied with CARC 252 or CARC 16 and RARC M127."
        ]
        return [
            Section("3", "Requirements", tuple(paragraphs), table),
            Section(
                "4",
                "Exceptions",
                (
                    "Documentation previously supplied with an approved prior authorization may be "
                    "referenced by authorization number instead of being re-attached.",
                ),
            ),
        ], tuple(c.code for c in coded)
    if topic is PolicyTopic.BILLING_CODING:
        imaging = [c for c in cat.PROCEDURES if not c.ancillary]
        table = Table(
            "Diagnosis consistency",
            ("Service code", "Consistent diagnoses (ICD-10-CM)"),
            tuple((c.code, ", ".join(c.related_dx)) for c in imaging),
        )
        notes = [
            "Each service line must point to a diagnosis consistent with the service. "
            "Inconsistent diagnosis pointers are denied with CARC 11.",
            "Corrected claims must use frequency code 7 and reference the original claim.",
        ]
        for conflict in cat.PLANTED_CONFLICTS:
            if conflict.payer_code == p and conflict.topic_b is topic:
                notes.append(conflict.statement_b)
        return [Section("3", "Coding Rules", tuple(notes), table)], tuple(c.code for c in imaging)
    if topic is PolicyTopic.COORDINATION_OF_BENEFITS:
        return [
            Section(
                "3",
                "Requirements",
                (
                    "When a member has more than one coverage, the primary payer must "
                    "adjudicate the claim first. Secondary claims must include the primary "
                    "payer's remittance.",
                    "Claims billed as primary when other primary coverage exists are denied with "
                    "CARC 22 (RARC MA04).",
                ),
                Table(
                    "Order of benefit determination",
                    ("Situation", "Primary coverage"),
                    (
                        ("Member is the subscriber", "Member's own plan"),
                        (
                            "Dependent child, both parents covered",
                            "Parent whose birthday falls earlier in the year",
                        ),
                        ("Active employee plan and retiree plan", "Active employee plan"),
                    ),
                ),
            ),
        ], ()
    # APPEALS
    paragraphs = [
        f"Appeals must be received within {payer.appeal_days} days of the denial "
        "date and include the denial remittance, a statement of the issue and "
        "supporting records.",
        "Corrected claims are not appeals and must follow the corrected claim filing limit.",
    ]
    for conflict in cat.PLANTED_CONFLICTS:
        if conflict.payer_code == p and conflict.topic_b is topic:
            paragraphs.append(conflict.statement_b)
    return [
        Section(
            "3",
            "Appeal Process",
            tuple(paragraphs),
            Table(
                "Appeal levels",
                ("Level", "Deadline (days)", "Decision time (days)"),
                (
                    ("First-level appeal", str(payer.appeal_days), "30"),
                    ("Second-level appeal", "60", "30"),
                ),
            ),
        )
    ], ()


def build_policy_content(
    payer_code: str, topic: PolicyTopic, rule: cat.RuleVersion, previous: cat.RuleVersion | None
) -> PolicyContent:
    payer = cat.PAYERS_BY_CODE[payer_code]
    title = cat.TOPIC_TITLES[topic]
    code = cat.policy_code(payer_code, topic)
    middle, service_codes = _requirements(payer, topic, rule)
    related = [
        cat.policy_code(payer_code, t)
        for t in (PolicyTopic.APPEALS, PolicyTopic.DOCUMENTATION)
        if t is not topic
    ]
    tail_number = str(len(middle) + 3)
    history = [f"{rule.label}: effective {rule.effective.isoformat()}"]
    if previous is not None:
        history.append(
            f"{previous.label}: effective {previous.effective.isoformat()}, "
            f"superseded on {rule.effective.isoformat()}"
        )
    sections = (
        *_common_head(payer, topic, title),
        *middle,
        Section(
            tail_number,
            "Related Policies (synthetic references)",
            tuple(f"See {ref}." for ref in related),
        ),
        Section(str(int(tail_number) + 1), "Revision History", tuple(history)),
    )
    summary = (
        f"{title} for {payer.name}, version {rule.label}, effective {rule.effective.isoformat()}."
    )
    return PolicyContent(
        policy_code=code,
        payer_code=payer_code,
        payer_name=payer.name,
        topic=topic,
        title=title,
        version_label=rule.label,
        effective_date=rule.effective,
        expiration_date=rule.expiration,
        supersedes=previous.label if previous else None,
        service_codes=service_codes,
        summary=summary,
        sections=sections,
    )


def all_policy_contents() -> list[PolicyContent]:
    contents: list[PolicyContent] = []
    for payer in cat.PAYERS:
        for topic in PolicyTopic:
            previous: cat.RuleVersion | None = None
            for rule in cat.policy_versions(payer.code, topic):
                contents.append(build_policy_content(payer.code, topic, rule, previous))
                previous = rule
    return contents
