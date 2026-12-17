"""Reproducible synthetic healthcare dataset generator.

Approach: for every claim slot a *compliant* claim is drafted first (coverage active, eligibility
verified, authorization obtained where the payer requires it on the date of service, required
documents attached, covered diagnosis, filed on time). A scenario then switches specific
"modes" (e.g. authorization missing, filed late), and `_finalize` derives authorizations,
submissions, denials and ground-truth labels from those modes. Denials are therefore always
explained by the relational data and the versioned catalogue rules.

All randomness flows from one `random.Random(seed)` and one seeded Faker instance; no wall-clock
values are used, so the same seed and size reproduce byte-identical output.
"""

from __future__ import annotations

import random
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from faker import Faker

from denial_agent.domain.enums import (
    AuthorizationStatus,
    ClaimStatus,
    ClaimType,
    DenialCategory,
    EligibilitySource,
    EligibilityStatus,
    EvalSplit,
    EvidenceSufficiency,
    EvidenceType,
    ExpectedOutcome,
    FindingStatus,
    FindingType,
    FrequencyCode,
    GroupCode,
    InvestigationOrigin,
    InvestigationStatus,
    LineStatus,
    NetworkStatus,
    PolicyTopic,
    PolicyVersionStatus,
    ProviderType,
    ReviewDecisionType,
    ReviewTaskStatus,
    RoleName,
    Scenario,
    Sex,
    StatusSource,
    SubmissionStatus,
    SubscriberRelationship,
)
from denial_agent.domain.identifiers import claim_number, synthetic_npi
from denial_agent.synthetic import catalog as cat
from denial_agent.synthetic.dataset import Dataset, Row
from denial_agent.synthetic.policies import all_policy_contents

SIZES: Final = {"small": 100, "medium": 1000, "large": 10_000}
CENT: Final = Decimal("0.01")
STATES: Final = ("IL", "WI", "IN", "MI", "OH", "MN", "IA", "MO")
AREA_CODES: Final = ("312", "414", "317", "616", "614", "612", "515", "314")

T_TENANTS, T_ROLES, T_USERS, T_USER_ROLES = (
    "auth.tenants",
    "auth.roles",
    "auth.users",
    "auth.user_roles",
)
T_PAYERS, T_PLANS, T_PATIENTS, T_PROVIDERS = (
    "core.payers",
    "core.insurance_plans",
    "core.patients",
    "core.providers",
)
T_COVERAGE, T_ELIG = "core.patient_coverage", "core.eligibility_records"
T_CLAIMS, T_LINES = "core.claims", "core.claim_line_items"
T_SUBMISSIONS, T_STATUS = "core.claim_submissions", "core.claim_status_history"
T_AUTHS, T_AUTH_CODES = "core.prior_authorizations", "core.authorization_service_codes"
T_DENIALS, T_CARC, T_RARC, T_MAP = (
    "core.denial_records",
    "core.carc_codes",
    "core.rarc_codes",
    "core.denial_code_mappings",
)
T_POLICIES, T_VERSIONS = "policy.payer_policies", "policy.policy_versions"
T_INV, T_FIND, T_EVID, T_EVENTS = (
    "agent.investigations",
    "agent.investigation_findings",
    "agent.investigation_evidence",
    "agent.investigation_events",
)
T_TASKS, T_DECISIONS = "agent.review_tasks", "agent.review_decisions"
T_LABELS, T_ANOMALIES, T_CONFLICTS, T_MANIFESTS = (
    "eval_truth.claim_labels",
    "eval_truth.intentional_anomalies",
    "eval_truth.policy_conflicts",
    "eval_truth.dataset_manifests",
)


def money(value: Decimal | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def at(day: date, hour: int = 12) -> datetime:
    return datetime.combine(day, time(hour, 0), tzinfo=UTC)


@dataclass
class LineDraft:
    id: uuid.UUID
    code: str
    units: int
    dx_pointers: list[int]
    billed: Decimal
    allowed: Decimal | None = None
    paid: Decimal = Decimal("0.00")
    status: str = LineStatus.PAID.value


@dataclass
class ClaimDraft:
    id: uuid.UUID
    scenario: Scenario
    tenant_id: uuid.UUID
    patient: Row
    provider: Row
    coverage: Row
    payer: cat.PayerSpec
    dos: date
    lines: list[LineDraft]
    dx: list[str]
    variant: str | None = None
    components: tuple[Scenario, ...] = ()
    auth_mode: str = "valid"  # valid | missing | invalid_number | expired | mismatch
    docs_missing: bool = False
    dx_mismatch: bool = False
    mn_fail: bool = False
    excluded: bool = False
    eligibility_mode: str = "active"  # active | inactive | terminated | conflict
    late_filing: bool = False
    cob_wrong_order: bool = False
    generic_insufficient: bool = False
    duplicate_of: ClaimDraft | None = None
    # materialised values
    number: str = ""
    submitted_auth_number: str | None = None
    auth_row: Row | None = None
    attachments: list[str] = field(default_factory=list)
    missing_docs: list[str] = field(default_factory=list)
    first_submitted: date | None = None
    received: date | None = None
    adjudicated: date | None = None
    denials: list[tuple[GroupCode, str, str | None, int | None, Scenario]] = field(
        default_factory=list
    )
    evidence: list[dict[str, Any]] = field(default_factory=list)
    status: str = ClaimStatus.PAID.value

    @property
    def primary(self) -> LineDraft:
        return self.lines[0]


class SyntheticGenerator:
    def __init__(self, seed: int = 42, size: str = "small") -> None:
        if size not in SIZES:
            raise ValueError(f"size must be one of {sorted(SIZES)}")
        self.seed = seed
        self.size = size
        self.n_claims = SIZES[size]
        self.rng = random.Random(seed)
        self.fake = Faker("en_US")
        self.fake.seed_instance(seed)
        self.ds = Dataset(name=f"{size}_seed{seed}", seed=seed, size_name=size)
        self.users: dict[tuple[uuid.UUID, str], uuid.UUID] = {}
        self.plans_by_payer: dict[str, list[Row]] = defaultdict(list)
        self.providers: dict[tuple[uuid.UUID, str], list[Row]] = defaultdict(list)
        self.patient_pool: dict[uuid.UUID, list[tuple[Row, Row]]] = defaultdict(list)
        self.policy_versions: dict[tuple[str, str], Row] = {}
        self.auth_numbers: set[str] = set()
        self.trace_ids: set[str] = set()
        self.drafts: list[ClaimDraft] = []
        self.mrn_counter: Counter[uuid.UUID] = Counter()

    # ------------------------------------------------------------------ helpers
    def uid(self) -> uuid.UUID:
        return uuid.UUID(int=self.rng.getrandbits(128), version=4)

    def day_between(self, start: date, end: date) -> date:
        return start + timedelta(days=self.rng.randint(0, max(0, (end - start).days)))

    def digits(self, n: int) -> str:
        return "".join(str(self.rng.randint(0, 9)) for _ in range(n))

    def alnum(self, n: int) -> str:
        return "".join(self.rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(n))

    def anomaly(self, table: str, record_id: uuid.UUID, kind: str, description: str) -> None:
        self.ds.add(
            T_ANOMALIES,
            {
                "id": cat.stable_uuid("anomaly", f"{self.ds.name}:{table}:{record_id}:{kind}"),
                "dataset_name": self.ds.name,
                "table_name": table,
                "record_id": record_id,
                "anomaly_type": kind,
                "description": description,
            },
        )

    # ------------------------------------------------------------------ reference data
    def _reference_data(self) -> None:
        for tenant in cat.TENANTS:
            self.ds.add(
                T_TENANTS,
                {
                    "id": cat.stable_uuid("tenant", tenant.code),
                    "tenant_code": tenant.code,
                    "name": tenant.name,
                    "is_active": True,
                    "is_synthetic": True,
                },
            )
        for role, description in cat.ROLE_DESCRIPTIONS.items():
            self.ds.add(
                T_ROLES,
                {
                    "id": cat.stable_uuid("role", role.value),
                    "name": role.value,
                    "description": description,
                },
            )
        for index, tenant in enumerate(cat.TENANTS):
            tenant_id = cat.stable_uuid("tenant", tenant.code)
            people = list(cat.TENANT_USERS) + ([cat.PLATFORM_ADMIN] if index == 0 else [])
            for local, display, roles in people:
                email = f"{local}@{tenant.domain}"
                user_id = cat.stable_uuid("user", email)
                self.users[(tenant_id, local)] = user_id
                self.ds.add(
                    T_USERS,
                    {
                        "id": user_id,
                        "tenant_id": tenant_id,
                        "email": email,
                        "display_name": f"{display} ({tenant.code})",
                        "is_active": True,
                    },
                )
                for role in roles:
                    self.ds.add(
                        T_USER_ROLES,
                        {"user_id": user_id, "role_id": cat.stable_uuid("role", role.value)},
                    )
        for payer in cat.PAYERS:
            payer_id = cat.stable_uuid("payer", payer.code)
            self.ds.add(
                T_PAYERS,
                {
                    "id": payer_id,
                    "payer_code": payer.code,
                    "name": payer.name,
                    "payer_type": payer.payer_type.value,
                    "timely_filing_days": payer.timely_filing_days,
                    "corrected_claim_days": payer.corrected_claim_days,
                    "is_synthetic": True,
                },
            )
            for plan_code, plan_name, plan_type in payer.plans:
                row = self.ds.add(
                    T_PLANS,
                    {
                        "id": cat.stable_uuid("plan", plan_code),
                        "payer_id": payer_id,
                        "plan_code": plan_code,
                        "name": f"{plan_name} (SYNTHETIC)",
                        "plan_type": plan_type.value,
                        "is_active": True,
                    },
                )
                self.plans_by_payer[payer.code].append(row)
        for code, description in cat.CARC_CODES.items():
            self.ds.add(
                T_CARC, {"code": code, "description": description, "is_synthetic_description": True}
            )
        for code, (description, rarc_type) in cat.RARC_CODES.items():
            self.ds.add(
                T_RARC,
                {
                    "code": code,
                    "description": description,
                    "rarc_type": rarc_type.value,
                    "is_synthetic_description": True,
                },
            )
        for carc, rarc, category, priority in cat.DENIAL_CODE_MAPPINGS:
            self.ds.add(
                T_MAP,
                {
                    "id": cat.stable_uuid("mapping", f"{carc}:{rarc}:{category}"),
                    "carc_code": carc,
                    "rarc_code": rarc,
                    "denial_category": category.value,
                    "priority": priority,
                },
            )
        self._policies()

    def _policies(self) -> None:
        seen: set[str] = set()
        for content in all_policy_contents():
            policy_id = cat.stable_uuid("policy", content.policy_code)
            if content.policy_code not in seen:
                seen.add(content.policy_code)
                self.ds.add(
                    T_POLICIES,
                    {
                        "id": policy_id,
                        "policy_code": content.policy_code,
                        "payer_id": cat.stable_uuid("payer", content.payer_code),
                        "topic": content.topic.value,
                        "title": content.title,
                        "is_synthetic": True,
                    },
                )
            expired = (
                content.expiration_date is not None
                and content.expiration_date <= cat.REFERENCE_DATE
            )
            version_key = f"{content.policy_code}@{content.version_label}"
            supersedes = (
                cat.stable_uuid("policy_version", f"{content.policy_code}@{content.supersedes}")
                if content.supersedes
                else None
            )
            row = self.ds.add(
                T_VERSIONS,
                {
                    "id": cat.stable_uuid("policy_version", version_key),
                    "policy_id": policy_id,
                    "version_label": content.version_label,
                    "effective_date": content.effective_date,
                    "expiration_date": content.expiration_date,
                    "status": (
                        PolicyVersionStatus.SUPERSEDED if expired else PolicyVersionStatus.ACTIVE
                    ).value,
                    "summary": content.summary,
                    "applicable_service_codes": list(content.service_codes),
                    "supersedes_version_id": supersedes,
                    "content_sha256": content.content_sha256(),
                },
            )
            self.policy_versions[(content.policy_code, content.version_label)] = row
        for conflict in cat.PLANTED_CONFLICTS:
            self.ds.add(
                T_CONFLICTS,
                {
                    "id": cat.stable_uuid("conflict", conflict.code),
                    "conflict_code": conflict.code,
                    "payer_code": conflict.payer_code,
                    "policy_code_a": cat.policy_code(conflict.payer_code, conflict.topic_a),
                    "policy_code_b": cat.policy_code(conflict.payer_code, conflict.topic_b),
                    "service_codes": list(conflict.service_codes),
                    "description": conflict.description,
                },
            )

    # ------------------------------------------------------------------ people
    def _providers(self) -> None:
        extra = max(0, self.n_claims // 400)
        for tenant in cat.TENANTS:
            tenant_id = cat.stable_uuid("tenant", tenant.code)
            for specialty in cat.SPECIALTIES:
                for _ in range(1 + extra):
                    is_org = specialty in ("laboratory", "radiology", "durable_medical_equipment")
                    if is_org:
                        label = specialty.replace("_", " ").title()
                        name = f"{self.fake.city()} {label} (SYNTHETIC)"
                    else:
                        name = f"{self.fake.last_name()}, {self.fake.first_name()} MD (SYNTHETIC)"
                    row = self.ds.add(
                        T_PROVIDERS,
                        {
                            "id": self.uid(),
                            "tenant_id": tenant_id,
                            "npi": synthetic_npi("9" + self.digits(8)),
                            "name": name,
                            "provider_type": (
                                ProviderType.ORGANIZATION if is_org else ProviderType.INDIVIDUAL
                            ).value,
                            "specialty": specialty,
                            "network_status": (
                                NetworkStatus.IN_NETWORK
                                if self.rng.random() < 0.9
                                else NetworkStatus.OUT_OF_NETWORK
                            ).value,
                            "phone": None if self.rng.random() < 0.2 else self._phone(),
                        },
                    )
                    self.providers[(tenant_id, specialty)].append(row)

    def _phone(self) -> str:
        area, line = self.rng.choice(AREA_CODES), f"01{self.rng.randint(0, 99):02d}"
        style = self.rng.random()
        if style < 0.6:
            return f"{area}-555-{line}"
        if style < 0.8:
            return f"({area}) 555-{line}"
        return f"{area}555{line}"  # inconsistent source formatting

    def _new_patient(self, tenant_id: uuid.UUID) -> Row:
        self.mrn_counter[tenant_id] += 1
        tenant_code = next(
            t.code for t in cat.TENANTS if cat.stable_uuid("tenant", t.code) == tenant_id
        )
        female = self.rng.random() < 0.52
        return self.ds.add(
            T_PATIENTS,
            {
                "id": self.uid(),
                "tenant_id": tenant_id,
                "mrn": f"MRN-{tenant_code[-3:]}-{self.mrn_counter[tenant_id]:07d}",
                "first_name": self.fake.first_name_female()
                if female
                else self.fake.first_name_male(),
                "middle_name": None if self.rng.random() < 0.55 else self.fake.first_name(),
                "last_name": self.fake.last_name(),
                "date_of_birth": self.day_between(date(1940, 1, 1), date(2012, 12, 31)),
                "sex": (Sex.FEMALE if female else Sex.MALE).value,
                "address_state": None if self.rng.random() < 0.05 else self.rng.choice(STATES),
                "phone": None if self.rng.random() < 0.15 else self._phone(),
                "is_synthetic": True,
            },
        )

    def _new_coverage(
        self,
        patient: Row,
        payer: cat.PayerSpec,
        *,
        order: int = 1,
        effective: date | None = None,
        termination: date | None = None,
    ) -> Row:
        plan = self.rng.choice(self.plans_by_payer[payer.code])
        return self.ds.add(
            T_COVERAGE,
            {
                "id": self.uid(),
                "tenant_id": patient["tenant_id"],
                "patient_id": patient["id"],
                "plan_id": plan["id"],
                "member_id": f"{payer.short}{self.alnum(9)}",
                "group_number": None if self.rng.random() < 0.3 else f"GRP{self.digits(6)}",
                "coverage_order": order,
                "relationship_to_subscriber": self.rng.choice(
                    [SubscriberRelationship.SELF.value] * 6
                    + [SubscriberRelationship.SPOUSE.value, SubscriberRelationship.CHILD.value]
                ),
                "effective_date": effective or self.day_between(date(2021, 1, 1), date(2024, 6, 1)),
                "termination_date": termination,
            },
        )

    def _patients(self) -> None:
        per_tenant = max(10, int(self.n_claims * 0.55) // len(cat.TENANTS))
        payer_weights = [0.26, 0.22, 0.2, 0.14, 0.18]
        for tenant in cat.TENANTS:
            tenant_id = cat.stable_uuid("tenant", tenant.code)
            for _ in range(per_tenant):
                patient = self._new_patient(tenant_id)
                payer = self.rng.choices(cat.PAYERS, weights=payer_weights)[0]
                coverage = self._new_coverage(patient, payer)
                if self.rng.random() < 0.05:  # legitimate secondary coverage, billed correctly
                    other = self.rng.choice([p for p in cat.PAYERS if p is not payer])
                    self._new_coverage(patient, other, order=2)
                self.patient_pool[tenant_id].append((patient, coverage))
                if self.rng.random() < 0.02:
                    self._duplicate_patient(patient)

    def _duplicate_patient(self, patient: Row) -> None:
        self.mrn_counter[patient["tenant_id"]] += 1
        dob = patient["date_of_birth"]
        conflicting = self.rng.random() < 0.3
        mrn_seq = self.mrn_counter[patient["tenant_id"]]
        dup = self.ds.add(
            T_PATIENTS,
            {
                **patient,
                "id": self.uid(),
                "mrn": patient["mrn"].rsplit("-", 1)[0] + f"-{mrn_seq:07d}",
                "first_name": patient["first_name"].upper(),
                "last_name": patient["last_name"].upper(),
                "middle_name": None,
                "date_of_birth": dob + timedelta(days=1) if conflicting else dob,
            },
        )
        self.anomaly(
            T_PATIENTS,
            dup["id"],
            "duplicate_source_record",
            "Same person registered twice with a different MRN and name formatting.",
        )
        if conflicting:
            self.anomaly(
                T_PATIENTS,
                dup["id"],
                "conflicting_records",
                "Duplicate registration has a date of birth that differs by one day.",
            )

    # ------------------------------------------------------------------ scenario plan
    def _scenario_plan(self) -> list[Scenario]:
        denied_total = round(self.n_claims * cat.DENIED_SHARE)
        specs = list(cat.SCENARIOS.values())
        total_weight = sum(s.weight for s in specs)
        quotas = {s.scenario: max(2, int(denied_total * s.weight / total_weight)) for s in specs}
        remainder = denied_total - sum(quotas.values())
        order = sorted(specs, key=lambda s: -(denied_total * s.weight / total_weight) % 1)
        for spec in order[: max(0, remainder)]:
            quotas[spec.scenario] += 1
        plan = [scenario for scenario, n in quotas.items() for _ in range(n)]
        plan += [Scenario.APPROVED] * (self.n_claims - len(plan))
        return plan

    # ------------------------------------------------------------------ claim drafting
    def _candidates(self, payer: cat.PayerSpec, dos: date, need: str) -> list[str]:
        out = []
        for proc in cat.PROCEDURES:
            if proc.ancillary:
                continue
            excluded = cat.is_excluded(payer.code, proc.code, dos)
            if need == "excluded":
                ok = excluded
            elif excluded:
                ok = False
            elif need == "auth":
                ok = cat.auth_required(payer.code, proc.code, dos)
            elif need == "docs":
                ok = bool(proc.required_docs)
            elif need == "mn":
                covered = cat.covered_indications(payer.code, proc.code, dos)
                ok = bool(covered) and any(d not in covered for d in proc.related_dx)
            else:
                ok = True
            if ok:
                out.append(proc.code)
        return out

    def _dos(self, payer: cat.PayerSpec, *, late: bool = False) -> date:
        start, end = cat.SERVICE_WINDOW
        latest = cat.REFERENCE_DATE - timedelta(
            days=payer.timely_filing_days + 100 if late else 100
        )
        return self.day_between(start, min(end, latest))

    def _pick_patient(self, tenant_id: uuid.UUID) -> tuple[Row, Row]:
        return self.rng.choice(self.patient_pool[tenant_id])

    def _draft(  # noqa: PLR0912 - one branch per coverage-construction variant
        self,
        scenario: Scenario,
        needs: tuple[str, ...],
        *,
        late: bool = False,
        payer_code: str | None = None,
        code: str | None = None,
        dedicated: str | None = None,
    ) -> ClaimDraft:
        tenant_id = cat.stable_uuid("tenant", self.rng.choice(cat.TENANTS).code)
        for _ in range(200):
            if dedicated:
                payer = (
                    cat.PAYERS_BY_CODE[payer_code] if payer_code else self.rng.choice(cat.PAYERS)
                )
                patient, coverage = self._new_patient(tenant_id), None
            else:
                patient, coverage = self._pick_patient(tenant_id)
                payer = next(
                    p
                    for p in cat.PAYERS
                    if self.plans_by_payer[p.code]
                    and any(pl["id"] == coverage["plan_id"] for pl in self.plans_by_payer[p.code])
                )
                if payer_code and payer.code != payer_code:
                    continue
            dos = self._dos(payer, late=late)
            need = needs[0] if needs else "any"
            candidates = [code] if code else self._candidates(payer, dos, need)
            for extra_need in needs[1:]:
                candidates = [
                    c for c in candidates if c in self._candidates(payer, dos, extra_need)
                ]
            if candidates:
                break
        else:  # pragma: no cover - catalogue guarantees candidates
            raise RuntimeError(f"no procedure satisfies {needs} for {scenario}")
        primary = cat.PROCEDURES_BY_CODE[self.rng.choice(candidates)]
        if dedicated in ("expired_coverage", "eligibility_conflict"):
            termination = dos - timedelta(days=self.rng.randint(5, 60))
            coverage = self._new_coverage(
                patient,
                payer,
                effective=termination - timedelta(days=self.rng.randint(300, 900)),
                termination=termination,
            )
        elif dedicated == "cob":
            other = self.rng.choice([p for p in cat.PAYERS if p is not payer])
            self._new_coverage(patient, other, order=1)
            coverage = self._new_coverage(patient, payer, order=2)
        elif dedicated:
            coverage = self._new_coverage(patient, payer)
        if coverage is None:  # pragma: no cover - every dedicated path assigns coverage
            raise RuntimeError(f"no coverage built for dedicated={dedicated!r}")
        covered = cat.covered_indications(payer.code, primary.code, dos)
        dx = [self.rng.choice(covered or primary.related_dx)]
        lines = [self._line(primary, [1])]
        for _ in range(self.rng.choices((0, 1, 2), weights=(0.5, 0.35, 0.15))[0]):
            ancillary = self.rng.choice([p for p in cat.PROCEDURES if p.ancillary])
            if any(line.code == ancillary.code for line in lines):
                continue
            ancillary_dx = self.rng.choice(ancillary.related_dx)
            if ancillary_dx not in dx:
                dx.append(ancillary_dx)
            lines.append(self._line(ancillary, [dx.index(ancillary_dx) + 1]))
        provider = self.rng.choice(self.providers[(tenant_id, primary.specialty)])
        return ClaimDraft(
            id=self.uid(),
            scenario=scenario,
            tenant_id=tenant_id,
            patient=patient,
            provider=provider,
            coverage=coverage,
            payer=payer,
            dos=dos,
            lines=lines,
            dx=dx,
        )

    def _line(self, proc: cat.ProcedureSpec, pointers: list[int]) -> LineDraft:
        units = self.rng.randint(1, proc.max_units)
        billed = money(proc.base_price * units * Decimal(str(self.rng.uniform(0.92, 1.12))))
        return LineDraft(
            id=self.uid(), code=proc.code, units=units, dx_pointers=pointers, billed=billed
        )

    # ------------------------------------------------------------------ scenario application
    def _build(self, scenario: Scenario) -> ClaimDraft:  # noqa: PLR0912, PLR0915 - scenario dispatch
        s = Scenario
        if scenario is s.APPROVED:
            return self._draft(scenario, ())
        if scenario is s.MISSING_PRIOR_AUTH:
            d = self._draft(scenario, ("auth",))
            d.auth_mode = "missing"
        elif scenario is s.INVALID_AUTH_NUMBER:
            d = self._draft(scenario, ("auth",))
            d.auth_mode = "invalid_number"
        elif scenario is s.EXPIRED_AUTH:
            d = self._draft(scenario, ("auth",))
            d.auth_mode = "expired"
        elif scenario is s.AUTH_SERVICE_MISMATCH:
            d = self._draft(scenario, ("auth",))
            d.auth_mode = "mismatch"
        elif scenario is s.INACTIVE_ELIGIBILITY:
            d = self._draft(scenario, (), dedicated="inactive")
            d.eligibility_mode = "inactive"
        elif scenario is s.EXPIRED_COVERAGE:
            d = self._draft(scenario, (), dedicated="expired_coverage")
            d.eligibility_mode = "terminated"
        elif scenario is s.MISSING_DOCUMENTATION:
            d = self._draft(scenario, ("docs",))
            d.docs_missing = True
        elif scenario is s.TIMELY_FILING:
            d = self._draft(scenario, (), late=True)
            d.late_filing = True
        elif scenario is s.DX_PX_MISMATCH:
            d = self._draft(scenario, ())
            d.dx_mismatch = True
        elif scenario is s.MEDICAL_NECESSITY:
            d = self._draft(scenario, ("mn",))
            d.mn_fail = True
        elif scenario is s.COVERAGE_EXCLUSION:
            d = self._draft(scenario, ("excluded",))
            d.excluded = True
        elif scenario is s.COORDINATION_OF_BENEFITS:
            d = self._draft(scenario, (), dedicated="cob")
            d.cob_wrong_order = True
        elif scenario is s.MULTIPLE_DENIAL_REASONS:
            first, second = self.rng.choice(cat.MULTIPLE_COMBINATIONS)
            needs = {
                s.MISSING_PRIOR_AUTH: "auth",
                s.EXPIRED_AUTH: "auth",
                s.MISSING_DOCUMENTATION: "docs",
                s.MEDICAL_NECESSITY: "mn",
            }
            wanted = tuple(needs[x] for x in (first, second) if x in needs)
            late = s.TIMELY_FILING in (first, second)
            d = self._draft(scenario, wanted, late=late)
            d.components = (first, second)
            for component in d.components:
                self._apply_component(d, component)
            return d
        else:  # CONFLICTING_OR_INSUFFICIENT
            variant = self.rng.choice(cat.CONFLICT_VARIANTS)
            if variant == "eligibility_coverage_conflict":
                d = self._draft(scenario, (), dedicated="eligibility_conflict")
                d.eligibility_mode = "conflict"
            elif variant == "policy_conflict":
                d = self._draft(
                    scenario, (), payer_code="PYR-TDW", code="73721", dedicated="policy_conflict"
                )
                d.auth_mode = "missing"
            else:
                d = self._draft(scenario, ())
                d.generic_insufficient = True
            d.variant = variant
            return d
        d.components = (scenario,)
        return d

    def _apply_component(self, d: ClaimDraft, component: Scenario) -> None:
        s = Scenario
        if component is s.MISSING_PRIOR_AUTH:
            d.auth_mode = "missing"
        elif component is s.EXPIRED_AUTH:
            d.auth_mode = "expired"
        elif component is s.MISSING_DOCUMENTATION:
            d.docs_missing = True
        elif component is s.DX_PX_MISMATCH:
            d.dx_mismatch = True
        elif component is s.MEDICAL_NECESSITY:
            d.mn_fail = True
        elif component is s.TIMELY_FILING:
            d.late_filing = True

    # ------------------------------------------------------------------ materialisation
    def _auth_number(self, payer: cat.PayerSpec) -> str:
        while True:
            number = f"AUTH-{payer.short}-{self.digits(8)}"
            if number not in self.auth_numbers:
                self.auth_numbers.add(number)
                return number

    def _authorization(
        self,
        d: ClaimDraft,
        codes: list[str],
        valid_from: date | None,
        valid_to: date | None,
        status: AuthorizationStatus,
    ) -> Row:
        requested = (valid_from or d.dos) - timedelta(days=self.rng.randint(3, 20))
        auth = self.ds.add(
            T_AUTHS,
            {
                "id": self.uid(),
                "tenant_id": d.tenant_id,
                "auth_number": self._auth_number(d.payer),
                "patient_id": d.patient["id"],
                "provider_id": d.provider["id"],
                "coverage_id": d.coverage["id"],
                "payer_id": cat.stable_uuid("payer", d.payer.code),
                "status": status.value,
                "requested_date": requested,
                "decision_date": (
                    requested + timedelta(days=self.rng.randint(1, 5))
                    if status is not AuthorizationStatus.PENDING
                    else None
                ),
                "valid_from": valid_from,
                "valid_to": valid_to,
                "units_approved": self.rng.randint(1, 4),
            },
        )
        for code in codes:
            self.ds.add(
                T_AUTH_CODES,
                {
                    "id": self.uid(),
                    "tenant_id": d.tenant_id,
                    "authorization_id": auth["id"],
                    "procedure_code": code,
                    "units_approved": None if self.rng.random() < 0.3 else 1,
                },
            )
        return auth

    def _finalize_auth(self, d: ClaimDraft) -> None:
        auth_codes = [ln.code for ln in d.lines if cat.auth_required(d.payer.code, ln.code, d.dos)]
        if not auth_codes or d.auth_mode == "missing":
            if auth_codes:
                d.evidence.append(
                    {
                        "type": EvidenceType.AUTHORIZATION_RECORD.value,
                        "finding": "no_authorization_on_file",
                        "procedure_code": auth_codes[0],
                    }
                )
            return
        start = d.dos - timedelta(days=self.rng.randint(5, 40))
        end = d.dos + timedelta(days=self.rng.randint(30, 120))
        if d.auth_mode == "expired":
            end = d.dos - timedelta(days=self.rng.randint(3, 45))
            start = end - timedelta(days=self.rng.randint(30, 90))
            status = self.rng.choice([AuthorizationStatus.EXPIRED, AuthorizationStatus.APPROVED])
            auth = self._authorization(d, auth_codes, start, end, status)
            d.evidence.append(
                {
                    "type": EvidenceType.AUTHORIZATION_RECORD.value,
                    "finding": "authorization_window_excludes_dos",
                    "auth_number": auth["auth_number"],
                    "valid_to": end.isoformat(),
                }
            )
            self.anomaly(
                T_CLAIMS,
                d.id,
                "auth_window_excludes_dos",
                "Claim references an authorization whose validity ended before DOS.",
            )
        elif d.auth_mode == "mismatch":
            alternatives = [c for c in cat.AUTH_RULES[d.payer.code][0].codes if c not in auth_codes]
            approved = [self.rng.choice(sorted(alternatives))]
            auth = self._authorization(d, approved, start, end, AuthorizationStatus.APPROVED)
            d.evidence.append(
                {
                    "type": EvidenceType.AUTHORIZATION_RECORD.value,
                    "finding": "authorized_codes_exclude_billed_code",
                    "auth_number": auth["auth_number"],
                    "authorized_codes": approved,
                    "billed_code": auth_codes[0],
                }
            )
            self.anomaly(
                T_CLAIMS,
                d.id,
                "auth_code_mismatch",
                "Claim references an authorization approved for a different service.",
            )
        else:
            auth = self._authorization(d, auth_codes, start, end, AuthorizationStatus.APPROVED)
            if self.rng.random() < 0.08:
                auth["units_approved"] = None
                self.anomaly(
                    T_AUTHS,
                    auth["id"],
                    "incomplete_authorization",
                    "Approved authorization is missing the approved unit count.",
                )
        d.auth_row = auth
        d.submitted_auth_number = auth["auth_number"]
        if d.auth_mode == "invalid_number":
            real = auth["auth_number"]
            digits = list(real[-8:])
            i = self.rng.randint(0, 6)
            digits[i], digits[i + 1] = digits[i + 1], digits[i]
            if digits == list(real[-8:]):
                digits[-1] = str((int(digits[-1]) + 1) % 10)
            d.submitted_auth_number = real[:-8] + "".join(digits)
            d.evidence.append(
                {
                    "type": EvidenceType.AUTHORIZATION_RECORD.value,
                    "finding": "submitted_number_not_found",
                    "submitted_auth_number": d.submitted_auth_number,
                    "closest_auth_number": real,
                }
            )
            self.anomaly(
                T_CLAIMS,
                d.id,
                "invalid_auth_reference",
                "Submitted authorization number does not exist (transposed digits).",
            )

    def _finalize_codes(self, d: ClaimDraft) -> None:
        primary = cat.PROCEDURES_BY_CODE[d.primary.code]
        if d.dx_mismatch:
            d.dx[0] = self.rng.choice([x for x in cat.UNRELATED_DX if x not in d.dx])
            d.evidence.append(
                {
                    "type": EvidenceType.CLAIM_RECORD.value,
                    "finding": "diagnosis_inconsistent_with_procedure",
                    "procedure_code": primary.code,
                    "diagnosis_code": d.dx[0],
                }
            )
        if d.mn_fail:
            covered = cat.covered_indications(d.payer.code, primary.code, d.dos)
            options = [x for x in primary.related_dx if x not in covered]
            d.dx[0] = self.rng.choice(options)
            d.evidence.append(
                {
                    "type": EvidenceType.CLAIM_RECORD.value,
                    "finding": "diagnosis_not_a_covered_indication",
                    "procedure_code": primary.code,
                    "diagnosis_code": d.dx[0],
                }
            )
        if d.excluded:
            d.evidence.append(
                {
                    "type": EvidenceType.CLAIM_RECORD.value,
                    "finding": "service_code_excluded_from_coverage",
                    "procedure_code": primary.code,
                }
            )
        required = [doc for ln in d.lines for doc in cat.required_documents(ln.code)]
        if d.docs_missing:
            d.missing_docs = list(primary.required_docs)
            d.attachments = [doc for doc in required if doc not in d.missing_docs]
            d.evidence.append(
                {
                    "type": EvidenceType.SUBMISSION_RECORD.value,
                    "finding": "required_documents_not_attached",
                    "missing_documents": d.missing_docs,
                }
            )
        else:
            d.attachments = sorted(set(required))

    def _finalize_eligibility(self, d: ClaimDraft) -> None:
        status = {
            "active": EligibilityStatus.ACTIVE,
            "inactive": EligibilityStatus.INACTIVE,
            "terminated": EligibilityStatus.TERMINATED,
            "conflict": EligibilityStatus.ACTIVE,
        }[d.eligibility_mode]
        note = {"inactive": "Member coverage suspended", "terminated": "Coverage terminated"}
        canonical = d.coverage["member_id"]
        raw = canonical
        roll = self.rng.random()
        if roll < 0.15:
            raw = canonical.lower()
        elif roll < 0.25:
            raw = f"{canonical[:3]}-{canonical[3:8]}-{canonical[8:]}"
        elif roll < 0.3:
            raw = f" {canonical} "
        record = self.ds.add(
            T_ELIG,
            {
                "id": self.uid(),
                "tenant_id": d.tenant_id,
                "coverage_id": d.coverage["id"],
                "verified_at": at(
                    d.dos - timedelta(days=self.rng.randint(0, 5)), self.rng.randint(8, 17)
                ),
                "checked_for_date": d.dos,
                "status": status.value,
                "source": self.rng.choice(list(EligibilitySource)).value,
                "source_member_id_raw": raw,
                "response_note": note.get(d.eligibility_mode),
            },
        )
        if raw != canonical:
            self.anomaly(
                T_ELIG,
                record["id"],
                "inconsistent_formatting",
                "Member ID formatted differently from the coverage record.",
            )
        if self.rng.random() < 0.05:
            dup = self.ds.add(
                T_ELIG, {**record, "id": self.uid(), "source_member_id_raw": canonical.lower()}
            )
            self.anomaly(
                T_ELIG,
                dup["id"],
                "duplicate_source_record",
                "Same eligibility response stored twice by the source system.",
            )
        if d.eligibility_mode == "inactive":
            d.evidence.append(
                {
                    "type": EvidenceType.ELIGIBILITY_RECORD.value,
                    "finding": "inactive_on_date_of_service",
                }
            )
        elif d.eligibility_mode in ("terminated", "conflict"):
            d.evidence.append(
                {
                    "type": EvidenceType.COVERAGE_RECORD.value,
                    "finding": "coverage_terminated_before_dos",
                    "termination_date": d.coverage["termination_date"].isoformat(),
                }
            )
            self.anomaly(
                T_CLAIMS,
                d.id,
                "claim_outside_coverage_period",
                "Claim date of service is after the billed coverage terminated.",
            )
        if d.eligibility_mode == "conflict":
            d.evidence.append(
                {
                    "type": EvidenceType.ELIGIBILITY_RECORD.value,
                    "finding": "eligibility_reports_active_despite_termination",
                }
            )
            self.anomaly(
                T_ELIG,
                record["id"],
                "conflicting_records",
                "Eligibility response says active but coverage terminated before DOS.",
            )

    def _finalize_submissions(self, d: ClaimDraft) -> None:
        if d.duplicate_of is not None:
            original = d.duplicate_of
            if original.first_submitted is None:  # pragma: no cover - originals finalize first
                raise RuntimeError(f"duplicate source claim {original.id} was never submitted")
            submitted = original.first_submitted + timedelta(days=self.rng.randint(10, 40))
        elif d.late_filing:
            submitted = d.dos + timedelta(days=d.payer.timely_filing_days + self.rng.randint(5, 60))
        else:
            limit = min(45, d.payer.timely_filing_days - 15)
            submitted = d.dos + timedelta(days=self.rng.randint(2, limit))
        attempts = 1
        if not d.late_filing and d.duplicate_of is None and self.rng.random() < 0.05:
            attempts = 2  # clearinghouse rejection followed by a clean resubmission
        submissions = []
        for number in range(1, attempts + 1):
            sent = submitted + timedelta(days=(number - 1) * self.rng.randint(2, 6))
            submissions.append(
                self.ds.add(
                    T_SUBMISSIONS,
                    {
                        "id": self.uid(),
                        "tenant_id": d.tenant_id,
                        "claim_id": d.id,
                        "submission_number": number,
                        "frequency_code": FrequencyCode.ORIGINAL.value,
                        "submitted_date": sent,
                        "received_date": sent + timedelta(days=self.rng.randint(0, 2)),
                        "clearinghouse_trace_id": self._trace_id(),
                        "attachment_types": list(d.attachments),
                        "submission_status": (
                            SubmissionStatus.REJECTED
                            if number < attempts
                            else SubmissionStatus.ADJUDICATED
                        ).value,
                    },
                )
            )
        accepted = submissions[-1]
        d.first_submitted = submitted
        d.received = accepted["received_date"]
        d.adjudicated = d.received + timedelta(days=self.rng.randint(7, 30))
        if attempts > 1:
            self.anomaly(
                T_CLAIMS,
                d.id,
                "multiple_submissions",
                "Claim was rejected by the clearinghouse and resubmitted.",
            )
        if d.late_filing:
            d.evidence.append(
                {
                    "type": EvidenceType.SUBMISSION_RECORD.value,
                    "finding": "received_after_filing_limit",
                    "days_after_service": (d.received - d.dos).days,
                    "limit_days": d.payer.timely_filing_days,
                }
            )
        if d.docs_missing:
            pass  # evidence already recorded from attachments
        d._submissions = submissions  # type: ignore[attr-defined]

    def _trace_id(self) -> str:
        while True:
            value = f"TRN{self.digits(12)}"
            if value not in self.trace_ids:
                self.trace_ids.add(value)
                return value

    def _finalize_denials(self, d: ClaimDraft) -> None:  # noqa: PLR0912 - per-scenario CARC rules
        s = Scenario
        components: list[Scenario] = list(d.components)
        if d.scenario is s.CONFLICTING_OR_INSUFFICIENT:
            components = []
            if d.variant == "eligibility_coverage_conflict":
                d.denials.append((GroupCode.CO, "27", None, None, d.scenario))
            elif d.variant == "policy_conflict":
                d.denials.append((GroupCode.CO, "197", None, 0, d.scenario))
            else:
                d.denials.append((GroupCode.CO, "16", None, None, d.scenario))
        if d.duplicate_of is not None:
            d.evidence.append(
                {
                    "type": EvidenceType.CLAIM_RECORD.value,
                    "finding": "matches_previously_adjudicated_claim",
                    "original_claim_id": str(d.duplicate_of.id),
                }
            )
        for component in components:
            spec = cat.SCENARIOS[component]
            group, carc, rarc = self.rng.choice(spec.denial_options)
            d.denials.append((group, carc, rarc, 0 if spec.line_level else None, component))
        denied_lines: set[int] = set()
        for _, _, _, line_idx, _ in d.denials:
            denied_lines.update(range(len(d.lines)) if line_idx is None else {line_idx})
        for index, line in enumerate(d.lines):
            if index in denied_lines:
                line.status, line.allowed, line.paid = LineStatus.DENIED.value, None, money(0)
            else:
                line.allowed = money(line.billed * Decimal(str(self.rng.uniform(0.55, 0.85))))
                line.paid, line.status = line.allowed, LineStatus.PAID.value
        if not d.denials:
            d.status = ClaimStatus.PAID.value
        elif len(denied_lines) == len(d.lines):
            d.status = ClaimStatus.DENIED.value
        else:
            d.status = ClaimStatus.PARTIALLY_DENIED.value

    def _write_claim(self, d: ClaimDraft) -> None:
        billed = sum((ln.billed for ln in d.lines), Decimal("0.00"))
        paid = sum((ln.paid for ln in d.lines), Decimal("0.00"))
        allowed_values = [ln.allowed for ln in d.lines if ln.allowed is not None]
        self.ds.add(
            T_CLAIMS,
            {
                "id": d.id,
                "tenant_id": d.tenant_id,
                "claim_number": d.number,
                "patient_id": d.patient["id"],
                "provider_id": d.provider["id"],
                "coverage_id": d.coverage["id"],
                "payer_id": cat.stable_uuid("payer", d.payer.code),
                "claim_type": (
                    ClaimType.PROFESSIONAL if self.rng.random() < 0.85 else ClaimType.INSTITUTIONAL
                ).value,
                "service_date_from": d.dos,
                "service_date_to": d.dos,
                "place_of_service": None
                if self.rng.random() < 0.04
                else self.rng.choice(["11", "22", "24", "81", "12"]),
                "primary_diagnosis_code": d.dx[0],
                "diagnosis_codes": list(d.dx),
                "submitted_auth_number": d.submitted_auth_number,
                "total_billed": money(billed),
                "total_allowed": money(sum(allowed_values, Decimal("0")))
                if allowed_values
                else None,
                "total_paid": money(paid),
                "current_status": d.status,
            },
        )
        for number, line in enumerate(d.lines, start=1):
            proc = cat.PROCEDURES_BY_CODE[line.code]
            self.ds.add(
                T_LINES,
                {
                    "id": line.id,
                    "tenant_id": d.tenant_id,
                    "claim_id": d.id,
                    "line_number": number,
                    "procedure_code": line.code,
                    "code_system": proc.system.value,
                    "modifiers": ["RT"] if line.code in ("73721", "29881", "27447") else [],
                    "diagnosis_pointers": line.dx_pointers,
                    "units": line.units,
                    "billed_amount": line.billed,
                    "allowed_amount": line.allowed,
                    "paid_amount": line.paid,
                    "line_status": line.status,
                },
            )
        control = f"{d.payer.short}{self.digits(11)}"
        if d.adjudicated is None:  # pragma: no cover - set by _finalize_submissions
            raise RuntimeError(f"claim {d.id} has no adjudication date")
        for group, carc, rarc, line_idx, _ in d.denials:
            amount = (
                sum((ln.billed for ln in d.lines), Decimal("0"))
                if line_idx is None
                else d.lines[line_idx].billed
            )
            self.ds.add(
                T_DENIALS,
                {
                    "id": self.uid(),
                    "tenant_id": d.tenant_id,
                    "claim_id": d.id,
                    "claim_line_id": None if line_idx is None else d.lines[line_idx].id,
                    "group_code": group.value,
                    "carc_code": carc,
                    "rarc_code": rarc,
                    "denial_date": d.adjudicated,
                    "denied_amount": money(amount),
                    "payer_claim_control_number": control,
                },
            )
        self._status_history(d)

    def _status_history(self, d: ClaimDraft) -> None:
        events: list[tuple[str, datetime, StatusSource]] = []
        for sub in d._submissions:  # type: ignore[attr-defined]
            events.append(("submitted", at(sub["submitted_date"], 9), StatusSource.SYSTEM))
            if sub["submission_status"] == SubmissionStatus.REJECTED.value:
                events.append(
                    (
                        "rejected_by_clearinghouse",
                        at(sub["submitted_date"], 15),
                        StatusSource.CLEARINGHOUSE,
                    )
                )
            else:
                events.append(
                    (
                        "accepted_by_clearinghouse",
                        at(sub["submitted_date"], 15),
                        StatusSource.CLEARINGHOUSE,
                    )
                )
                events.append(
                    ("received_by_payer", at(sub["received_date"], 10), StatusSource.PAYER)
                )
        if d.adjudicated is None:  # pragma: no cover - set by _finalize_submissions
            raise RuntimeError(f"claim {d.id} has no adjudication date")
        events.append((f"adjudicated_{d.status}", at(d.adjudicated, 11), StatusSource.PAYER))
        for status, when, source in events:
            self.ds.add(
                T_STATUS,
                {
                    "id": self.uid(),
                    "tenant_id": d.tenant_id,
                    "claim_id": d.id,
                    "status": status,
                    "status_at": when,
                    "source": source.value,
                    "note": None,
                },
            )

    # ------------------------------------------------------------------ labels & splits
    def _applicable_policies(
        self, d: ClaimDraft, topics: tuple[PolicyTopic, ...]
    ) -> tuple[list[str], list[str]]:
        codes, versions = [], []
        for topic in topics:
            code = cat.policy_code(d.payer.code, topic)
            label = cat.applicable_policy_version(d.payer.code, topic, d.dos)
            codes.append(code)
            versions.append(f"{code}@{label}")
        return codes, versions

    def _label(self, d: ClaimDraft, split: EvalSplit, group: str) -> Row:
        s = Scenario
        topics: tuple[PolicyTopic, ...]
        if d.scenario is s.APPROVED:
            causes: list[str] = []
            outcome, topics, actions = ExpectedOutcome.NO_DENIAL, (), []
            review, sufficient = False, True
        elif d.scenario is s.CONFLICTING_OR_INSUFFICIENT:
            if d.variant == "eligibility_coverage_conflict":
                causes = [
                    DenialCategory.COVERAGE_EXPIRED.value,
                    DenialCategory.ELIGIBILITY_INACTIVE.value,
                ]
                outcome = ExpectedOutcome.ESCALATE_CONFLICTING_EVIDENCE
                topics = (PolicyTopic.ELIGIBILITY,)
            elif d.variant == "policy_conflict":
                causes = [DenialCategory.PRIOR_AUTH_MISSING.value]
                outcome = ExpectedOutcome.ESCALATE_CONFLICTING_EVIDENCE
                topics = (PolicyTopic.PRIOR_AUTHORIZATION, PolicyTopic.MEDICAL_NECESSITY)
                d.evidence.append(
                    {
                        "type": EvidenceType.POLICY_SECTION.value,
                        "finding": "policies_conflict",
                        "conflict_code": "CONFLICT-TDW-73721-AUTH",
                    }
                )
            else:
                causes = [DenialCategory.INSUFFICIENT_INFORMATION.value]
                outcome = ExpectedOutcome.ESCALATE_INSUFFICIENT_EVIDENCE
                topics = (PolicyTopic.DOCUMENTATION,)
                d.evidence.append(
                    {
                        "type": EvidenceType.CLAIM_RECORD.value,
                        "finding": "no_data_discrepancy_explains_denial",
                    }
                )
            actions = list(cat.SCENARIOS[s.CONFLICTING_OR_INSUFFICIENT].corrective_actions)
            review, sufficient = True, False
        else:
            components = d.components
            causes = [c.value for comp in components for c in cat.SCENARIOS[comp].categories]
            topic_list: list[PolicyTopic] = []
            actions = []
            for comp in components:
                topic_list += [t for t in cat.SCENARIOS[comp].topics if t not in topic_list]
                actions += list(cat.SCENARIOS[comp].corrective_actions)
            topics = tuple(topic_list)
            outcome = ExpectedOutcome.ROOT_CAUSE_IDENTIFIED
            review = cat.SCENARIOS[d.scenario].human_review_required or any(
                cat.SCENARIOS[c].human_review_required for c in components
            )
            sufficient = True
        codes, versions = self._applicable_policies(d, topics)
        evidence = [
            {
                "type": EvidenceType.DENIAL_RECORD.value,
                "carc": carc,
                "rarc": rarc,
                "group": group_code.value,
            }
            for group_code, carc, rarc, _, _ in d.denials
        ]
        evidence += [self._resolve_evidence(e) for e in d.evidence]
        evidence += [
            {"type": EvidenceType.POLICY_SECTION.value, "policy_version": v} for v in versions
        ]
        return {
            "claim_id": d.id,
            "claim_number": d.number,
            "dataset_name": self.ds.name,
            "scenario": d.scenario.value,
            "variant": d.variant
            or (
                "+".join(c.value for c in d.components)
                if d.scenario is s.MULTIPLE_DENIAL_REASONS
                else None
            ),
            "expected_root_causes": causes,
            "expected_outcome": outcome.value,
            "expected_evidence": evidence,
            "applicable_policy_codes": codes,
            "applicable_policy_versions": versions,
            "expected_corrective_actions": actions,
            "human_review_required": review,
            "evidence_sufficient": sufficient,
            "is_ambiguous": d.scenario is s.CONFLICTING_OR_INSUFFICIENT,
            "split": split.value,
            "split_group": group,
        }

    def _resolve_evidence(self, item: dict[str, Any]) -> dict[str, Any]:
        if "original_claim_id" in item:
            original = next(x for x in self.drafts if str(x.id) == item["original_claim_id"])
            return {
                "type": item["type"],
                "finding": item["finding"],
                "original_claim_number": original.number,
            }
        return item

    def _assign_splits(self) -> dict[uuid.UUID, EvalSplit]:
        groups: dict[uuid.UUID, list[ClaimDraft]] = defaultdict(list)
        for d in self.drafts:
            groups[d.patient["id"]].append(d)
        strata: dict[str, list[uuid.UUID]] = defaultdict(list)
        for patient_id in sorted(groups, key=str):
            scenarios = sorted(
                {
                    d.scenario.value
                    for d in groups[patient_id]
                    if d.scenario is not Scenario.APPROVED
                }
            )
            strata[scenarios[0] if scenarios else Scenario.APPROVED.value].append(patient_id)
        assignment: dict[uuid.UUID, EvalSplit] = {}
        for stratum in sorted(strata):
            members = strata[stratum]
            self.rng.shuffle(members)
            n = len(members)
            n_heldout = max(1, round(n * cat.SPLIT_SHARES["heldout"])) if n >= 2 else 0
            n_history = round(n * cat.SPLIT_SHARES["history"]) if n >= 4 else 0
            for index, patient_id in enumerate(members):
                if index < n_heldout:
                    split = EvalSplit.HELDOUT
                elif index < n_heldout + n_history:
                    split = EvalSplit.HISTORY
                else:
                    split = EvalSplit.DEV
                assignment[patient_id] = split
        return assignment

    # ------------------------------------------------------------------ history
    def _historical_investigation(self, d: ClaimDraft, label: Row) -> None:
        reviewer = self.users[(d.tenant_id, "reviewer")]
        analyst = self.users[(d.tenant_id, "analyst")]
        if d.adjudicated is None:  # pragma: no cover - set by _finalize_submissions
            raise RuntimeError(f"claim {d.id} has no adjudication date")
        created = at(d.adjudicated + timedelta(days=self.rng.randint(2, 20)), 14)
        rejected = self.rng.random() < 0.1
        causes = label["expected_root_causes"]
        recorded_cause = causes[0] if causes else None
        if rejected:
            recorded_cause = self.rng.choice(
                [c.value for c in DenialCategory if c.value not in causes]
            )
        inv_id = self.uid()
        insufficient = not label["evidence_sufficient"]
        self.ds.add(
            T_INV,
            {
                "id": inv_id,
                "tenant_id": d.tenant_id,
                "claim_id": d.id,
                "initiated_by": analyst,
                "origin": InvestigationOrigin.HISTORICAL_IMPORT.value,
                "status": (
                    InvestigationStatus.REJECTED if rejected else InvestigationStatus.APPROVED
                ).value,
                "root_cause_category": None if insufficient else recorded_cause,
                "evidence_sufficiency": (
                    EvidenceSufficiency.INSUFFICIENT
                    if insufficient
                    else EvidenceSufficiency.SUFFICIENT
                ).value,
                "human_review_required": label["human_review_required"],
                "summary": "Historical manual investigation imported for synthetic testing.",
                "created_at": created,
                "completed_at": created + timedelta(days=2),
                "row_version": 1,
            },
        )
        ordinal = 0
        finding_id = None
        if recorded_cause and not insufficient:
            ordinal += 1
            finding_id = self.uid()
            self.ds.add(
                T_FIND,
                {
                    "id": finding_id,
                    "tenant_id": d.tenant_id,
                    "investigation_id": inv_id,
                    "ordinal": ordinal,
                    "finding_type": FindingType.ROOT_CAUSE.value,
                    "status": FindingStatus.CONFIRMED.value,
                    "category": recorded_cause,
                    "statement": f"Denial attributed to {recorded_cause}.",
                },
            )
        for action in label["expected_corrective_actions"]:
            ordinal += 1
            self.ds.add(
                T_FIND,
                {
                    "id": self.uid(),
                    "tenant_id": d.tenant_id,
                    "investigation_id": inv_id,
                    "ordinal": ordinal,
                    "finding_type": FindingType.RECOMMENDED_ACTION.value,
                    "status": FindingStatus.INFERRED.value,
                    "category": None,
                    "statement": action.replace("_", " "),
                },
            )
        for version in label["applicable_policy_versions"]:
            code, version_label = version.split("@")
            self.ds.add(
                T_EVID,
                {
                    "id": self.uid(),
                    "tenant_id": d.tenant_id,
                    "investigation_id": inv_id,
                    "finding_id": finding_id,
                    "evidence_type": EvidenceType.POLICY_SECTION.value,
                    "source_table": "policy.policy_versions",
                    "source_record_id": None,
                    "policy_version_id": self.policy_versions[(code, version_label)]["id"],
                    "section_path": "3",
                    "page": 1,
                    "quote": None,
                    "is_authoritative": True,
                },
            )
        self.ds.add(
            T_EVID,
            {
                "id": self.uid(),
                "tenant_id": d.tenant_id,
                "investigation_id": inv_id,
                "finding_id": finding_id,
                "evidence_type": EvidenceType.CLAIM_RECORD.value,
                "source_table": T_CLAIMS,
                "source_record_id": d.id,
                "policy_version_id": None,
                "section_path": None,
                "page": None,
                "quote": None,
                "is_authoritative": True,
            },
        )
        task_id = self.uid()
        action_hash = cat.stable_uuid("action", f"{inv_id}").hex
        evidence_version = cat.stable_uuid("evidence", f"{inv_id}").hex
        self.ds.add(
            T_TASKS,
            {
                "id": task_id,
                "tenant_id": d.tenant_id,
                "investigation_id": inv_id,
                "action_hash": action_hash,
                "evidence_version": evidence_version,
                "proposed_action": {"type": "accept_findings", "root_cause": recorded_cause},
                "reasons": ["historical_import"],
                "priority": 3,
                "status": (
                    ReviewTaskStatus.REJECTED if rejected else ReviewTaskStatus.APPROVED
                ).value,
                "idempotency_key": f"historical:{inv_id}",
                "created_at": created,
            },
        )
        self.ds.add(
            T_DECISIONS,
            {
                "id": self.uid(),
                "tenant_id": d.tenant_id,
                "review_task_id": task_id,
                "reviewer_id": reviewer,
                "decision": (
                    ReviewDecisionType.REJECT if rejected else ReviewDecisionType.APPROVE
                ).value,
                "comment": "Root cause not supported by the claim record." if rejected else None,
                "action_hash": action_hash,
                "evidence_version": evidence_version,
                "decided_at": created + timedelta(days=2),
            },
        )
        for seq, (event, offset) in enumerate(
            (("imported", 0), ("review_task_created", 0), ("review_decided", 2)), start=1
        ):
            self.ds.add(
                T_EVENTS,
                {
                    "tenant_id": d.tenant_id,
                    "investigation_id": inv_id,
                    "seq": seq,
                    "event_type": event,
                    "occurred_at": created + timedelta(days=offset),
                    "payload": {"origin": "historical_import"},
                },
            )

    def _standalone_pending_auths(self) -> None:
        for tenant_id, pool in sorted(self.patient_pool.items(), key=lambda kv: str(kv[0])):
            for patient, coverage in pool:
                if self.rng.random() >= 0.02:
                    continue
                payer = next(
                    p
                    for p in cat.PAYERS
                    if any(pl["id"] == coverage["plan_id"] for pl in self.plans_by_payer[p.code])
                )
                provider = self.rng.choice(self.providers[(tenant_id, "radiology")])
                auth = self.ds.add(
                    T_AUTHS,
                    {
                        "id": self.uid(),
                        "tenant_id": tenant_id,
                        "auth_number": self._auth_number(payer),
                        "patient_id": patient["id"],
                        "provider_id": provider["id"],
                        "coverage_id": coverage["id"],
                        "payer_id": cat.stable_uuid("payer", payer.code),
                        "status": AuthorizationStatus.PENDING.value,
                        "requested_date": self.day_between(*cat.SERVICE_WINDOW),
                        "decision_date": None,
                        "valid_from": None,
                        "valid_to": None,
                        "units_approved": None,
                    },
                )
                self.ds.add(
                    T_AUTH_CODES,
                    {
                        "id": self.uid(),
                        "tenant_id": tenant_id,
                        "authorization_id": auth["id"],
                        "procedure_code": "72148",
                        "units_approved": None,
                    },
                )
                self.anomaly(
                    T_AUTHS,
                    auth["id"],
                    "incomplete_authorization",
                    "Pending authorization request without decision or validity window.",
                )

    # ------------------------------------------------------------------ orchestration
    def generate(self) -> Dataset:
        self._reference_data()
        self._providers()
        self._patients()
        plan = self._scenario_plan()
        self.rng.shuffle(plan)
        duplicates = [s for s in plan if s is Scenario.DUPLICATE_SUBMISSION]
        for scenario in [s for s in plan if s is not Scenario.DUPLICATE_SUBMISSION]:
            draft = self._build(scenario)
            self._finalize_auth(draft)
            self._finalize_codes(draft)
            self._finalize_eligibility(draft)
            self._finalize_submissions(draft)
            self._finalize_denials(draft)
            self.drafts.append(draft)
        approved = [d for d in self.drafts if d.scenario is Scenario.APPROVED]
        for _ in duplicates:
            original = self.rng.choice(approved)
            dup = ClaimDraft(
                id=self.uid(),
                scenario=Scenario.DUPLICATE_SUBMISSION,
                tenant_id=original.tenant_id,
                patient=original.patient,
                provider=original.provider,
                coverage=original.coverage,
                payer=original.payer,
                dos=original.dos,
                lines=[
                    LineDraft(
                        id=self.uid(),
                        code=ln.code,
                        units=ln.units,
                        dx_pointers=list(ln.dx_pointers),
                        billed=ln.billed,
                    )
                    for ln in original.lines
                ],
                dx=list(original.dx),
                components=(Scenario.DUPLICATE_SUBMISSION,),
                duplicate_of=original,
                submitted_auth_number=original.submitted_auth_number,
                attachments=list(original.attachments),
            )
            self._finalize_eligibility(dup)
            self._finalize_submissions(dup)
            self._finalize_denials(dup)
            self.drafts.append(dup)
        # Claim numbers follow submission order, so they leak nothing about scenarios.
        ordered = sorted(self.drafts, key=lambda d: (d.first_submitted, d.id.int))
        for sequence, draft in enumerate(ordered, start=1):
            draft.number = claim_number(sequence)
        for draft in ordered:
            self._write_claim(draft)
        splits = self._assign_splits()
        for draft in ordered:
            split = splits[draft.patient["id"]]
            label = self.ds.add(T_LABELS, self._label(draft, split, str(draft.patient["id"])))
            if split is EvalSplit.HISTORY and draft.scenario is not Scenario.APPROVED:
                self._historical_investigation(draft, label)
        self._standalone_pending_auths()
        self.ds.add(
            T_MANIFESTS,
            {
                "dataset_name": self.ds.name,
                "seed": self.seed,
                "size_name": self.size,
                "claim_count": len(self.drafts),
                "generator_version": cat.GENERATOR_VERSION,
                "content_sha256": "pending",
                "loaded_at": None,
            },
        )
        manifest_row = self.ds.rows(T_MANIFESTS)[0]
        manifest_row["content_sha256"] = self._content_hash_excluding_manifest()
        return self.ds

    def _content_hash_excluding_manifest(self) -> str:
        saved = self.ds.tables.pop(T_MANIFESTS)
        try:
            return self.ds.content_sha256()
        finally:
            self.ds.tables[T_MANIFESTS] = saved


def generate_dataset(seed: int = 42, size: str = "small") -> Dataset:
    return SyntheticGenerator(seed=seed, size=size).generate()


def role_user_email(tenant_code: str, role: RoleName) -> str:
    """Email of the seeded user holding `role` (first match) in a tenant; used by tooling/tests."""
    tenant = next(t for t in cat.TENANTS if t.code == tenant_code)
    for local, _, roles in (*cat.TENANT_USERS, cat.PLATFORM_ADMIN):
        if role in roles:
            return f"{local}@{tenant.domain}"
    raise LookupError(role)
