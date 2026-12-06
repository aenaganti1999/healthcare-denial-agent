# PLAN.md — Implementation plan

Status: **Phase 0 complete (pending user review).** Phases follow PROJECT_SPEC §26, with one structural change. **Phase 2 ends in a thin end-to-end slice**: one denial scenario, investigated deterministically with the mock LLM, cited and reviewable. Every later phase widens a working system instead of integrating at the end (ADR-001).

Every acceptance criterion is a command that passes or a number that is measured. "Works" is never a criterion.

---

## 1. Feature classification

### Mandatory (Definition of Done, spec §28)
Postgres schema + migrations · 10k synthetic claims + ground truth · ingestion (PDF, scanned PDF via OCR, DOCX, HTML, MD, TXT, CSV, JSON, DB records) · fixed / recursive / token / sentence / structure-aware / parent-child / table-aware chunking · local embeddings + embedding-space isolation · pgvector dense + Postgres FTS + hybrid RRF · metadata and effective-date filtering · cross-encoder reranker (measured) · context builder · grounded structured generation + deterministic citation verification · 14 skills + registry with progressive disclosure, validation, versioning, tracing · 14 typed tools · controlled harness with budgets · LangGraph workflow + Postgres checkpoints + interrupts · HITL bound approvals · idempotency, durable queue, restart recovery · MCP servers (2) + MCP tool adapter · memory layers with approval-gated promotion · provider abstraction (mock + Anthropic + OpenAI + Ollama verified; Azure + Gemini implemented, opt-in tests) · JWT auth, RBAC, tenant RLS · prompt-injection defenses · ≥100 eval cases (dev + held-out) + retrieval eval set · OTel + Prometheus + audit trail · Streamlit dashboard · FastAPI endpoints (spec §21) · CI · Docker Compose.

### Experimental (built, off by default, evaluated, labelled)
HyDE · semantic chunking · LLM query decomposition / multi-query · contextual retrieval (LLM chunk context) · corrective retrieval policy variants · semantic cache · LLM skill-selection tie-break · near-duplicate MinHash · true-BM25 (`bm25s`) comparison · second embedding model comparison (bge-small) · LLM-as-judge for qualitative criteria.

### Optional extensions (interface + adapter, opt-in)
Docling layout parser (`[layout]` extra, ~1.5 GB) · Redis cache / MinIO object store (`full` profile) · Langfuse adapter · Jaeger (`obs` profile) · external reranker (Cohere) · Ragas/DeepEval (`[eval-extra]`) · graph-based retrieval · cloud deployment architecture document.

### Future work (documented only)
Pinecone / OpenSearch adapters · subagents · real payer/clearinghouse integration (explicitly out of scope) · SSO/OIDC.

---

## 2. Phases

### Phase 0 — Architecture and planning ✅ (this deliverable)
**Acceptance:** the 11 planning documents exist, the Mermaid diagrams render, and the user has reviewed the plan. Deferred to Phase 1: `DEVELOPMENT.md`, `README.md`, `docs/adr/` split. Deferred to Phase 8: `RUNBOOK.md`.

### Phase 1 — Foundation
Scope: repo skeleton, `pyproject.toml` + `uv.lock`, config loader, Compose (`core` profile), Alembic migrations for all schemas + DB roles + RLS, synthetic data generator (relational), FastAPI skeleton (`/health`, `/ready`, `/metrics`, auth stub), structlog, Makefile, pre-commit, basic CI.

| # | Acceptance criterion |
|---|---|
| 1.1 | `make setup && make db-up && make migrate` succeeds from a clean clone; `alembic downgrade base && upgrade head` round-trips |
| 1.2 | `make seed SEED=42` creates ≥10,000 claims across ≥5 payers, ≥3 tenants. The re-run with the same seed produces an identical table checksum |
| 1.3 | Every scenario in spec §2 is represented with ≥40 denied claims, and ground truth sits in `eval_truth` |
| 1.4 | Test proves `agent_ro` cannot SELECT `eval_truth.*` and cannot INSERT anywhere; RLS test proves tenant A cannot read tenant B rows |
| 1.5 | `GET /health` 200; `GET /ready` 503 when DB down, 200 when up; `/metrics` exposes Prometheus text |
| 1.6 | `make check` (ruff, mypy --strict on src, pytest unit) is green in CI on GitHub Actions |
| 1.7 | Cold `uv sync` (no extras) installs in ≤1.5 GB of venv disk |

### Phase 2 — RAG baseline + thin E2E slice
Scope: synthetic policy corpus generator (PDF/MD/HTML/DOCX, multi-payer, versions, deliberate conflicts, `SYNTHETIC` watermark), ingestion CLI (validate → store → parse PyMuPDF/docx/html/md/csv/json → normalize → metadata → chunk → embed → index), embedding spaces, dense retrieval with date and tenant filters, structured generation via mock, citation verifier, retrieval eval set v1, **thin E2E**: `POST /investigations` for *missing prior authorization* runs a linear pipeline (no LangGraph yet) to a `Findings` result with verified citations.

| # | Acceptance criterion |
|---|---|
| 2.1 | Corpus: ≥120 policy documents, ≥5 payers, ≥2 versions for ≥30 policies, ≥10 deliberate conflicts, all watermarked |
| 2.2 | Ingesting the corpus twice creates zero new versions the second time (hash dedupe); modifying one file creates exactly one new version |
| 2.3 | Inserting a 768-d vector into a 384-d space raises `EmbeddingDimensionMismatch` (test) |
| 2.4 | Retrieval eval set v1: ≥150 labelled queries with span-level relevance; dense baseline Recall@10, MRR and nDCG@10 **measured and committed** to `evals/reports/` |
| 2.5 | Date-filter test: a claim with DOS in 2025 never retrieves a policy version effective only in 2026 (0 violations over the eval set) |
| 2.6 | Citation verifier rejects altered quotes, non-retrieved chunk IDs and inapplicable versions (unit tests, 100% of crafted negatives) |
| 2.7 | E2E: investigation for 20 dev-set "missing auth" claims returns schema-valid results; every material statement has a verified citation (mock provider) |

### Phase 3 — Advanced RAG
Scope: OCR fallback (Tesseract) + scanned sample generation, table extraction, header/footer removal, all chunkers, FTS lexical, hybrid RRF, parent-child, query understanding (deterministic extractors + LLM rewrite with locked fields), cross-encoder reranker, MMR, context builder with authority ordering and conflict detection, retrieval cache, experiment runner. Docling is an optional extra.

| # | Acceptance criterion |
|---|---|
| 3.1 | OCR: on ≥20 generated scanned PDFs, character accuracy vs source text is measured and reported; OCR failure produces `ingestion_status=failed` with reason, never a silent empty doc |
| 3.2 | Experiment report compares ≥4 chunking strategies × ≥2 sizes, dense vs lexical vs hybrid, ±rerank, top-k ∈ {5,10,20}, with Recall@k, MRR, nDCG, p50/p95 latency. Default chunker and size set **from the report** and recorded as an ADR |
| 3.3 | HNSW vs exact search: recall@10 and latency measured at the actual corpus size plus a synthetic 10× and 100× scale-up; crossover documented |
| 3.4 | Query rewriting test: 100% of adversarial rewrites that try to change claim ID, payer, DOS or tenant are neutralized (locked fields win) |
| 3.5 | Conflict detection flags ≥90% of the planted conflicts in the corpus with ≤10% false-positive rate on the conflict test set |
| 3.6 | Cache test: same query from tenant B after tenant A → cache miss |

### Phase 4 — Skill-based architecture
Scope: 14 SKILL.md files with references, schemas and tests; skill registry (discover, validate, lock, select, load L1–L3, dependencies, trace); tool registry with 14 `ToolSpec`s; permission policy; deterministic CARC→category→skill mapping.

| # | Acceptance criterion |
|---|---|
| 4.1 | `make skills-validate` passes all 14 skills; mutating any SKILL.md without updating the lock fails validation |
| 4.2 | Validator rejects: missing section, unknown tool, dependency cycle, unapproved script, name/dir mismatch (one test each) |
| 4.3 | Skill-selection accuracy on dev cases ≥90% (deterministic path), measured |
| 4.4 | Token accounting shows L1 catalog ≤1,000 tokens; L2 loaded only for selected skills (trace assertion) |
| 4.5 | Tool contract tests: every tool validates input, returns its output model or a typed `ToolError`, and honours its timeout |

### Phase 5 — Agent harness and orchestration
Scope: LangGraph graph (§6 of ARCHITECTURE) with typed state, harness loop, budgets, loop detection, ActionProposal → AuthorizedAction, context manager with manifest and compaction, agentic retrieval loop, structured outputs + validation retry, report generation. Replaces the Phase 2 linear pipeline.

| # | Acceptance criterion |
|---|---|
| 5.1 | Generated workflow diagram (`docs/diagrams/workflow.mmd`) matches code (test regenerates and diffs) |
| 5.2 | All 12 scenario types complete on dev set with mock provider; no invalid state transitions (transition validator) |
| 5.3 | Budget tests: each budget kind exhausted → `escalated` with `budget_exceeded:<kind>`; no run exceeds its configured limit |
| 5.4 | Mock model proposes a tool outside its allowlist → rejected, audited, never executed (test) |
| 5.5 | Compaction test: after forced compaction, all pinned identifiers and pending-approval state are byte-identical |
| 5.6 | Invalid model JSON → ≤2 repair attempts → escalate (test) |

### Phase 6 — Durable execution and interoperability
Scope: AsyncPostgresSaver, Postgres job queue + worker + reaper + dead-letter, idempotency (API + tools), HITL interrupts with bound approvals, MCP servers + adapter, episodic memory with approval-gated promotion, circuit breakers.

| # | Acceptance criterion |
|---|---|
| 6.1 | Kill-9 recovery test: worker killed at 3 different nodes, a new worker completes, internal writes are exactly-once (row counts) |
| 6.2 | 20 concurrent `POST /investigations` with 10 duplicate idempotency keys → exactly 10 investigations |
| 6.3 | Approval with stale `evidence_version` or mismatched `action_hash` → 409; approval cannot be replayed for another task |
| 6.4 | MCP parity: each data tool returns identical validated output via native and MCP paths; unpinned MCP server refused |
| 6.5 | Rejected/unreviewed investigations never appear in `search_historical_investigations`; approved ones do (test) |
| 6.6 | Job exceeding `max_attempts` lands in `dead_letter` and is visible via API |

### Phase 7 — Security and evaluation
Scope: JWT auth + RBAC complete, rate limiting, request-size limits, redaction, injection scanner, untrusted-content wrapping, adversarial suites, full agent eval harness (trajectory, business, operational), ≥100 cases dev/held-out, regression thresholds, failure injection.

| # | Acceptance criterion |
|---|---|
| 7.1 | Security suite (SECURITY.md §7) runs in CI: cross-tenant, SQLi, path traversal, malicious SKILL.md, untrusted MCP, prompt-injection docs. **0 critical failures** |
| 7.2 | ≥100 eval cases (≥70 dev / ≥30 held-out), stratified across normal/ambiguous/adversarial/failure |
| 7.3 | Agent eval report with all EVALUATION.md §3 metrics measured on mock + ≥1 real provider (if the user supplies a key), with N≥3 repeats for real providers |
| 7.4 | Failure-injection tests for each spec §23 failure scenario pass |
| 7.5 | `make eval-smoke` regression gate fails CI when a critical metric drops below threshold (demonstrated by a deliberate regression in a test branch) |

### Phase 8 — Observability and deployment
Scope: OTel spans everywhere, Jaeger profile, Langfuse adapter, Streamlit (5 pages), full CI (format, lint, types, unit, integration with service containers, skills validation, bandit, pip-audit, eval smoke, docker build), Dockerfiles, RUNBOOK.md, backup and restore, rollback, cloud architecture doc.

| # | Acceptance criterion |
|---|---|
| 8.1 | One investigation yields a connected trace with spans for every node, tool and model call; no span attribute contains chunk text (test scans exported spans) |
| 8.2 | `docker compose --profile core up` + containerized api/worker/ui: E2E smoke passes |
| 8.3 | Dashboard shows measured metrics with run ID + date; illustrative values badged |
| 8.4 | `pg_dump` backup → drop → restore → investigation resumes (documented and executed once) |

### Phase 9 — Final verification
All spec §28 items checked against commands; final engineering report with measured results only; KNOWN_ISSUES complete.

---

## 3. Resource budget (laptop)

| Item | Disk | RAM (running) |
|---|---|---|
| Docker Desktop VM (capped) | ~2 GB image + data | ≤3 GB |
| pgvector/pg16 image + data | ~0.6 GB | ~300 MB |
| Python venv (base + torch CPU + sentence-transformers) | ~1.2 GB | — |
| Cross-encoder ms-marco-MiniLM-L-6-v2 | ~90 MB | ~200 MB |
| Synthetic data + corpus + parsed artifacts | ≤0.5 GB | — |
| Optional: Docling + models | +1.5 GB | +1.5 GB |
| Optional: Ollama llama3.2 (already present) | 0 | ~2.5 GB |

**Required before Phase 1:** ≥15 GB free disk is recommended (currently ~10 GB). See KNOWN_ISSUES K-01.
