# PROGRESS.md — Implementation progress log

**Resume point (verified 2026-12-17, HEAD `bb524eb` on `main-stage` + uncommitted test work):** Phase 1 is **partially implemented**. `make check` is now **green** without Docker or external services: ruff, ruff format, mypy --strict and **136 unit tests passed**. The tests cover config precedence, generator determinism, scenario coverage, referential integrity and log redaction. Still missing: the **FastAPI app, Dockerfile, CI, pre-commit, a seed/DB-load path, and any test against a real database**. The work since `bb524eb` is **uncommitted** (user asked for no commits). Next task: see "Next task" below.

## Status by phase

| Phase | Status | Verified by |
|---|---|---|
| 0 Architecture & planning | ✅ done (approved 2026-12-06; Q1–Q4 resolved, Q5 open) | Documents present |
| 1 Foundation | 🟡 partial: data layer unit-tested in memory; DB, API, CI pending | `make check` 2026-12-17 (136 passed) |
| 2–9 | not started | No `skills/`, `prompts/`, RAG, agent, API or eval code exists |

## Phase 1 task status (audited against source, 2026-12-17)

Under AGENTS.md, a feature counts as *implemented* only when a test exercises it. ✅ = covered by a passing unit test in `tests/unit/` (run by `make check`).

| Task | Status | Evidence / gap |
|---|---|---|
| P1.0 Docker Desktop running, capped at 3 GB | ❓ unknown | `docker info` hung during the audit (daemon not responsive) |
| P1.1 git, `.gitignore`, `.env.example`, README, DEVELOPMENT.md | 🟡 partial | Separate repo ✔ (branches `main`, `main-stage`, `feature-branch`; only `main-stage` has commits, pushed to `origin/main-stage`). `.gitignore` ✔, `.env.example` ✔ (dev placeholders only). **`README.md` is empty (0 bytes); `DEVELOPMENT.md` is missing** |
| P1.2 `pyproject.toml`, `uv.lock`, ruff/mypy/pytest config | ✅ | ruff, format and mypy --strict are clean (were 28 / 8 files / 5 errors). pytest `pythonpath=["src"]` added. **The project package is not installed in `.venv`**: tests use `pythonpath`, and `python -m denial_agent…` needs `uv sync`, which needs approval |
| P1.3 package skeleton + `config.py` + `container.py` | 🟡 partial | `config.py` ✅ `test_config.py` (overlay merge, env > YAML, kwargs > env, env var selects overlay, bad env rejected, secrets masked, missing password fails, prod guardrails). **`container.py` is missing** |
| P1.4 `docker-compose.yml` (pgvector :5433, healthcheck) | 🟡 code present, unverified | The postgres service is correct. Profile is `app`, not `core/full/obs` as planned. **The `migrate`/`api` services use `build: .`, but no Dockerfile exists** |
| P1.5 Alembic: schemas, roles, grants, RLS | 🟡 code present, unverified | One revision `50be51d6078f` (single head; 37 tables; `vector`, `btree_gist`; schema REVOKE/GRANT; RLS `tenant_isolation` + `evaluation_read_all`; downgrade defined). **Roles diverge from the plan:** `da_app`, `da_agent_ro`, `da_eval` (+ admin) instead of `agent_ro/agent_rw/app_rw/ingest_rw`. **There's no `rag` or `checkpoint` schema yet** (expected; those are Phase 2/6). No ADR records this. Never run; no round-trip test |
| P1.6 SQLAlchemy models + role-scoped engines | 🟡 code present, unverified | `persistence/models/{core,policy,agent,auth,eval_truth}.py`, `database.py` (`tenant_transaction`, `health`), `bootstrap.py` (login roles NOBYPASSRLS; refuses to drop non-`_test` DBs). No `agent_ro` INSERT or RLS test |
| P1.7 synthetic generator + scenario injectors + `eval_truth` | 🟡 in memory ✅, DB load ❌ | `test_synthetic_determinism.py` (same seed → same checksum at medium and at large/42; different seed differs; JSONL write/read round trip keeps the checksum; `include_truth=False` drops eval_truth). `test_scenario_coverage.py` (≥10k claims / ≥5 payers / ≥3 tenants; one label per claim; all 16 scenarios present; each of 15 denial scenarios ≥40 denied claims; approved claims never denied; dev and heldout contain every scenario; no ground-truth columns outside `eval_truth`). `test_referential_integrity.py` (unique PKs on all 37 tables; all 59 FKs, including 23 composite `(tenant_id, …)` FKs, resolve; labels → claims; denial tenant = claim tenant). **No CLI, no `make seed`, no loader into Postgres** |
| P1.8 CARC/RARC/category reference data | 🟡 partially tested | `synthetic/catalog.py` (14 CARC, 7 RARC, 28 mappings at small size). Also `synthetic/policies.py` (policy content model; 50 policies / 56 versions); this is early Phase 2 scope. ✅ every denial's CARC/RARC resolves (FK test). ❌ not yet tested: "every category maps ≥1 skill" (skills don't exist yet) |
| P1.9 FastAPI app, `/health`, `/ready`, `/metrics`, JWT stub, RBAC | ❌ not started | No `api/` module, no FastAPI app object. `Database.health()` exists for `/ready` |
| P1.10 structlog JSON + redaction | ✅ | `test_logging_redaction.py`: canary member ID / name / DOB / JWT / password are absent from JSON output (top-level, bound context, nested dict, list); non-sensitive context is preserved. Mutation-checked: removing `member_id` from `SENSITIVE_KEYS` fails the test |
| P1.11 Makefile + pre-commit | 🟡 partial | `Makefile`: `check` (lint + format-check + typecheck + test), `fmt`, `test`, `lint`, `format-check`, `typecheck`, `help`; uses `uv run --no-sync`. **Missing:** `setup`, `db-up`, `db-down`, `migrate`, `seed`, `api`; `.pre-commit-config.yaml` |
| P1.12 GitHub Actions | ❌ not started | No `.github/` |
| P1.13 Update planning docs | 🟡 this audit | PLAN/TASKS/KNOWN_ISSUES/DECISIONS have not been updated since 2026-12-06 |

### PLAN.md §2 Phase 1 acceptance criteria

| # | Criterion | Status |
|---|---|---|
| 1.1 | setup/db-up/migrate + downgrade/upgrade round-trip | ❌ no Makefile; never run |
| 1.2 | `make seed SEED=42`, ≥10k claims, ≥5 payers, ≥3 tenants, identical checksum | 🟡 in-memory part ✅ (unit tests); no seed command or DB table checksum |
| 1.3 | each scenario ≥40 denied claims, truth in `eval_truth` | 🟡 in-memory part ✅ (unit tests; min 299); not loaded into DB |
| 1.4 | `agent_ro` can't read `eval_truth` / INSERT; RLS tenant test | ❌ grants written, no test |
| 1.5 | `/health`, `/ready`, `/metrics` | ❌ no API |
| 1.6 | `make check` green in CI | 🟡 green locally (2026-12-17); no CI workflow |
| 1.7 | cold `uv sync` ≤1.5 GB | ✅ likely (venv 199 MB), not measured from a cold sync |

## Issues found during the audit
1. **Commit messages overstate completion.** "Complete phase 1" (e48a904) contains only planning docs. "completed phase 1" (bb524eb) adds the data layer but nothing else.
2. **Committed third-party PDF:** `Proposed Osteoarthritis Outcomes - 06-22-2023_0.pdf` (980 KB) sits in the repo root. Not opened during the audit. If it is real payer/policy text, it violates the "synthetic data only / no real payer policy text" rule (AGENTS.md, ADR-015). The user should confirm its origin, then remove it or move it out of the repo.
3. A role-model divergence from ARCHITECTURE/TASKS P1.5–P1.6 is undocumented. It needs an ADR, or the docs need to be aligned.
4. Compose references a missing Dockerfile; `docker compose --profile app up` would fail.
5. Branches `main` and `feature-branch` are empty refs with no commits.

## Next task
**Database integration path (PLAN 1.1–1.4):** add `make db-up`, `make migrate` and `make seed`, plus a dataset loader that inserts a `Dataset` into Postgres in FK order (`iter_tables_in_dependency_order` exists) and reports a DB table checksum. Then add `integration`-marked tests: alembic upgrade → downgrade → upgrade round trip; seed twice with the same seed gives an identical checksum; `da_agent_ro` cannot SELECT `eval_truth.*` or INSERT anywhere; RLS hides tenant B from tenant A.

Why this comes next: the migration, roles, grants and RLS are the largest untested Phase 1 surface. They carry the hard security rules (tenant isolation, ground truth never readable by the agent), and Phase 2 ingestion depends on a seeded database. The generator's output is now proven sound in memory, so DB failures will point at the schema or loader, not the data.

Prerequisites (user): (1) start Docker Desktop and confirm `docker info` responds (it hung on 2026-12-17); (2) approve `uv sync` to install the project package into `.venv`, which the `migrate` and bootstrap commands need.

---

## Log

### 2026-12-17 — Unit tests + green `make check`
- Added `tests/conftest.py` (session-scoped seed-42 large dataset, ~4 s) and 5 test modules under `tests/unit/`: 136 tests, all marked `unit`, no external services. `make check` passes (exit 0).
- **Defects fixed in `src/`:**
  - mypy: `_label` inferred `topics` as `tuple[()]`; now annotated `tuple[PolicyTopic, ...]`.
  - Removed a stale `type: ignore` in `config.py` and an unused `noqa` in `database.py`.
  - Replaced 5 `assert` invariants in `generator.py` with explicit `RuntimeError`s, because asserts are stripped under `python -O`.
  - Fixed import order and line lengths.
  - Lint-only edits: `in (...)` merge; justified per-function `noqa` for the complexity rules on the scenario dispatch functions (no refactor); `RUF012` ignored for `persistence/models/**` (SQLAlchemy `__table_args__` idiom).
  - Ran `ruff format` (7 source files, mechanical).
  - **Behaviour unchanged:** seed-42 `content_sha256` is identical before and after at small, medium and large.
- **Test-design corrections (not app defects):** `agent.investigation_events.id` is a DB-assigned identity, so the PK test skips autoincrement keys. Log tests capture via an in-memory `sys.stderr`, because structlog binds the stream at configure time.
- `pyproject.toml`: pytest `pythonpath=["src"]`; per-file ruff ignore above. New `Makefile`. No dependencies installed, nothing committed.

### 2026-12-17 — Project-state audit (read-only except this file)
- Read the planning docs, the git history (2 commits), and the source tree (23 Python modules, 1 migration).
- Ran ruff, mypy, `alembic heads`, and in-memory generator smoke checks (no files or DB written, no installs).
- Found PROGRESS.md 11 days stale: it still said "No application code exists".
- Recommended order: (1) tests + green `make check`; (2) a DB-backed integration path: Docker up, `bootstrap` + `alembic upgrade`/round-trip, a dataset loader + `make seed`, and role/RLS tests (PLAN 1.1–1.4); (3) the FastAPI skeleton (P1.9, PLAN 1.5); (4) `container.py`, Dockerfile, pre-commit, CI, README/DEVELOPMENT.md; (5) close Phase 1 doc updates (incl. a roles ADR).

### 2026-12-06 — Phase 0
**Environment inspection (read-only, nothing installed or changed):**

| Item | Finding |
|---|---|
| Hardware | Apple M1, 8 CPU, **8 GB RAM**, macOS 14.7.1 arm64 |
| Disk | **~10 GB free of 228 GB (95% used)** |
| Python | 3.12.11 (Homebrew), 3.13.5, 3.11.9 (pyenv); `uv` 0.10.1 |
| Existing `.venv` | (since replaced by a uv-managed Python 3.12.11 venv) |
| Postgres | native 16.8 (Homebrew), **running on :5432**, pgvector **not** installed |
| Docker | Docker Desktop 27.4.0 / Compose v2.31 installed; **daemon not running** |
| Redis / MinIO | not installed |
| Tesseract | 5.5.1, languages: eng, osd |
| Ollama | installed; models llama3.2 (3B, 2.0 GB), llama3 (8B, 4.7 GB), medllama2 (3.8 GB). Only llama3.2 is practical in 8 GB alongside the stack |
| HF cache | `sentence-transformers/all-MiniLM-L6-v2` present; no cross-encoder cached |
| Git | (resolved: the project now has its own repo) |

**Delivered:** AGENTS.md, CLAUDE.md, ARCHITECTURE.md, PLAN.md, TASKS.md, PROGRESS.md, DECISIONS.md (ADR-001…016), SECURITY.md, EVALUATION.md, DATA_DICTIONARY.md, KNOWN_ISSUES.md.

**Deferred per plan:** DEVELOPMENT.md and README.md (Phase 1), RUNBOOK.md (Phase 8), `docs/adr/` split (Phase 1), generated workflow diagram (Phase 5).
