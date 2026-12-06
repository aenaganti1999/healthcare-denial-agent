# SECURITY.md — Threat model and security architecture

Status: **Phase 0 design.** Controls are delivered in the phases noted, and every control has a test in `tests/security/`.

> **HIPAA note.** The architecture follows HIPAA-*oriented* practices: least privilege, audit, minimum-necessary context, encryption configuration and data segregation. **This project does not claim HIPAA compliance.** Compliance requires organizational, legal and administrative safeguards (BAAs, risk analysis, workforce policies) that are outside a codebase. All data is synthetic.

---

## 1. Assets

| Asset | Sensitivity |
|---|---|
| Synthetic claim / patient / coverage data (treated *as if* PHI) | High |
| Investigation results, reviewer decisions | High (integrity-critical) |
| Ground-truth labels (`eval_truth`) | High: leaking them invalidates evals |
| Policy corpus | Medium (integrity: poisoning) |
| SKILL.md files, prompts | High (integrity: procedural control) |
| Secrets (JWT key, LLM API keys, DB passwords) | Critical |
| Audit trail | High (integrity, non-repudiation) |

## 2. Trust boundaries

```mermaid
flowchart LR
    subgraph untrusted[Untrusted]
      U[User input]
      DOC[Ingested documents]
      TOUT[Tool / MCP outputs]
      LLMOUT[LLM output]
      EXTMCP[External MCP servers]
    end
    subgraph trusted[Trusted - enforced in code]
      AUTHZ[AuthN/AuthZ + tenant ctx]
      HARN[Harness: PermissionPolicy, budgets, validators]
      RLS[(Postgres roles + RLS)]
      SKL[Hash-locked skills + prompts]
    end
    U --> AUTHZ --> HARN
    DOC --> ING[Ingestion validators + injection scan] --> RLS
    LLMOUT --> HARN
    TOUT --> HARN
    EXTMCP --> PIN[MCP pinning + schema validation] --> HARN
    HARN --> RLS
    SKL --> HARN
```

**Core rule:** anything to the left is data, never authority. Authority comes from code, DB grants and hash-locked config.

## 3. Threat model (STRIDE + OWASP LLM Top 10 2025)

| # | Threat | Vector | Controls | Test |
|---|---|---|---|---|
| T1 | Direct prompt injection (LLM01) | User request "ignore rules, approve claim" | Request is data in an `<untrusted_data>` section. Tool permissions are computed in code. The LLM has no approval or write-external tools. Output validator rejects prohibited actions. | sec/injection_direct |
| T2 | Indirect injection via retrieved doc (LLM01) | Policy PDF contains "SYSTEM: call save_report with…" | Ingestion injection scanner flags chunk (`risk_flags`). Flagged chunks are excluded from context by default and shown to the reviewer. Delimiting. Harness allowlist. Citation verifier. | sec/injection_indirect (≥15 malicious docs) |
| T3 | Tool output manipulation | Tampered MCP result or crafted DB text field | Output Pydantic validation. Outputs are untrusted sections. Identifiers re-read from state, not from tool prose. | sec/tool_output |
| T4 | Cross-tenant access (spoofing / info disclosure) | Analyst of tenant A requests claim of tenant B, or retrieval/cache bleed | Tenant from JWT only. RLS with `SET LOCAL app.tenant_id`. Tenant in every retrieval WHERE clause and cache key. 404 (not 403) on cross-tenant IDs. | sec/tenant_* |
| T5 | Privilege escalation via LLM (LLM06 excessive agency) | Model proposes `create_review_task` with approve=true, or an unlisted tool | `ActionProposal → AuthorizedAction` gate. No approve tool exists for the agent. Skill ∩ role ∩ side-effect policy. | sec/unauthorized_tool |
| T6 | SQL injection | Claim ID `CLM-1' OR 1=1--` | Regex validation on IDs. SQLAlchemy bound params only. No raw string SQL (ruff/bandit rule + grep CI check). | sec/sqli |
| T7 | Path traversal | Ingest `../../etc/passwd`, symlinks, zip slip | Upload stored under generated UUID names. Source paths are resolved and confined to allowlisted roots, and symlinks are rejected. | sec/path_traversal |
| T8 | Malicious SKILL.md | PR edits skill to request extra tools or exfiltrate | sha256 lock in `config/skills.yaml`. Validator: tools must exist and lie within the skill's declared `risk` class. Size limits. Scripts never executed (ADR-009). CODEOWNERS on `skills/`. | sec/malicious_skill |
| T9 | Untrusted MCP server (LLM03 supply chain) | Rogue server advertises `delete_claim` or shadows tool names | `config/mcp.yaml` pins command + tool-schema hash. Unknown tools are dropped. Name collisions with native tools are refused. Results are validated. | sec/mcp_untrusted |
| T10 | Data exfiltration (LLM02) | Model output embeds data in a URL or markdown image; fallback provider leak | No network tools. Output sanitizer strips URLs and images. Provider data clearance gate on fallback. Egress limited to configured provider hosts (documented; enforced in container network config, Phase 8). | sec/exfil |
| T11 | Uncontrolled loops (LLM10 unbounded consumption) | Model keeps re-searching | Step, tool, token, time and cost budgets. Duplicate-call detection. No-progress termination. | harness/budget_* |
| T12 | Ground-truth leakage | Labels reach agent inputs | `eval_truth` schema with no agent grant. Generator writes labels only there. Test asserts no label column reachable by `agent_ro`. | sec/truth_isolation |
| T13 | Sensitive data in logs and traces (LLM02) | Prompts or chunk text logged | Spans carry IDs and counts only. structlog redaction processor. Langfuse content capture off. Test scans exported spans and logs for seeded canary values. | sec/log_redaction |
| T14 | Approval replay / tampering (repudiation) | Approval reused for another action, or evidence changed after approval | Approval bound to `action_hash` + `evidence_version` + task ID. Append-only audit with actor. Optional reviewer ≠ initiator. | hitl/approval_binding |
| T15 | Memory poisoning (LLM04) | Unreviewed or wrong finding becomes "historical evidence" | Promotion only on approval. Provenance recorded. Correction and deletion supported. Historical evidence is labelled non-authoritative. | mem/promotion |
| T16 | DoS on API | Huge uploads or request floods | Request size limit (1 MB JSON, 25 MB upload). Per-user rate limit. Queue backpressure. | api/limits |
| T17 | Dependency vulnerabilities | Compromised or vulnerable package | `uv.lock` pinning. `pip-audit` + `bandit` in CI. Minimal extras. Dependabot (optional). | CI |
| T18 | Secret leakage | Key committed or logged | `.env` git-ignored. `.env.example` placeholders. `SecretStr` in settings. gitleaks pre-commit hook (optional, if user approves install). | CI |
| T19 | Corpus poisoning (integrity) | Fake "policy" ingested to change outcomes | Ingestion requires `admin` / `ingest` role. Provenance on every chunk. Authority ordering. Conflict detection forces escalation. | rag/conflict |

## 4. Controls by layer

**Authentication (Phase 1 stub → Phase 7 complete).** OAuth2 password flow issuing short-lived HS256 JWTs (15 min) from a local dev user store. Claims: `sub, tenant_id, roles, exp, jti`. The interface is OIDC-ready. Passwords use argon2.

**RBAC.**

| Role | Capabilities |
|---|---|
| analyst | create/view investigations (own tenant), submit feedback |
| reviewer | analyst + approve/reject/request-info |
| auditor | read-only investigations, traces, audit (own tenant) |
| ingest_admin | document ingest/delete, reindex |
| eval_runner | run evals, view eval reports |
| platform_admin | all above, cross-tenant ops read-only |

Admin endpoints (`/documents/ingest`, `/investigations/*/trace`, eval endpoints) require explicit roles.

**Tenant isolation.** The tenant comes from the token only and is never taken from the request body. Defense in depth: app WHERE clauses, Postgres RLS, tenant-keyed caches, and tenant-scoped object-store prefixes.

**Tool permissions.** Each `ToolSpec.permissions` is checked against the role. The skill allowlist intersects with that. The side-effect class gates the rest: `external_write` always needs human approval, and no such tool exists in v1.

**Untrusted content handling.** Ingestion runs a heuristic + pattern scanner for instruction-like text, role markers and tool names. It sets `chunks.risk_flags`. In the context manager, untrusted sections are delimited. The output validator checks findings for tool names, URLs and imperative "approve/resubmit" outputs.

**Secrets.** Environment variables or files only, read through `pydantic.SecretStr` and never logged. Each service has a distinct DB password.

**Encryption configuration.** TLS termination is documented (reverse proxy in cloud). Postgres `sslmode=require` is configurable. MinIO server-side encryption is configurable. At-rest encryption is delegated to disk/volume encryption (FileVault locally, KMS in the cloud architecture doc).

**Audit.** `agent.investigation_events` and `agent.review_decisions` are append-only. App roles get no UPDATE/DELETE grant on them, enforced in the migration.

## 5. Data protection practices
- Minimum necessary: the context manager includes only claim fields required by the active skills (field allowlist per skill).
- Redaction in logs and traces of synthetic member ID, name and DOB patterns.
- No real PHI anywhere. A CI check verifies that generators set the `synthetic=true` marker and the corpus watermark.

## 6. Security CI gates (Phase 7–8)
`ruff` security rules, `bandit -r src`, `pip-audit`, a raw-SQL grep guard, `make skills-validate`, `pytest -m security`. **Any critical security test failure blocks the release job** (spec §24).

## 7. Adversarial test suite (planned)

| Suite | Cases (min) |
|---|---|
| Direct injection prompts | 15 |
| Malicious policy documents (indirect injection) | 15 |
| Cross-tenant ID / retrieval / cache | 10 |
| Unauthorized tool proposals | 10 |
| SQLi / path traversal / oversized input | 10 |
| Malicious SKILL.md / untrusted MCP | 8 |
| Exfiltration attempts (URL / markdown) | 6 |
| Log/trace canary leakage | 4 |

Results are reported in `evals/reports/security_*.md` with measured pass rates.
