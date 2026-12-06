# TASKS.md — Task backlog

Legend: `[ ]` todo · `[~]` in progress · `[x]` done (verified by the listed check) · `[!]` blocked.
Each task names its acceptance check. Phases 2–9 are broken down at the start of each phase.

## Phase 0 — Architecture and planning
- [x] P0.1 Inspect environment (hardware, Python, uv, Docker, Postgres, Tesseract, Ollama, disk). Check: findings in PROGRESS.md
- [x] P0.2 Analyze PROJECT_SPEC.md; classify mandatory/experimental/optional. Check: PLAN.md §1
- [x] P0.3 Architecture + Mermaid diagrams. Check: ARCHITECTURE.md
- [x] P0.4 ADRs. Check: DECISIONS.md (16 ADRs)
- [x] P0.5 Threat model. Check: SECURITY.md §3
- [x] P0.6 Evaluation design (datasets, metrics, gates). Check: EVALUATION.md
- [x] P0.7 Data dictionary. Check: DATA_DICTIONARY.md
- [x] P0.8 Phase plan with measurable acceptance criteria. Check: PLAN.md §2
- [x] P0.9 **User review of the architecture plan**. Approved 2026-12-06
- [x] P0.10 Resolve open questions Q1–Q4 (Q5 optional, open). See KNOWN_ISSUES "Resolved decisions"

## Phase 1 — Foundation
- [!] P1.0 Pre-req (user): start Docker Desktop and cap its memory at ~3 GB. Lean install approved at ~10 GB free disk
- [ ] P1.1 `git init` in project (if approved), `.gitignore`, `.env.example`, `README.md`, `DEVELOPMENT.md`. Check: `git status` clean after commit; no secrets (gitleaks or grep check)
- [ ] P1.2 `pyproject.toml` (Python 3.12, extras per ADR-002), `uv lock`, ruff/mypy/pytest config. Check: `uv sync` OK; venv ≤1.5 GB
- [ ] P1.3 Package skeleton `src/denial_agent/*` + `config.py` (pydantic-settings over `config/*.yaml`) + `container.py`. Check: unit test loads config with env override
- [ ] P1.4 `docker-compose.yml` with profiles core/full/obs; Postgres pgvector on :5433 with healthcheck. Check: `make db-up` → `pg_isready` OK; `CREATE EXTENSION vector` OK
- [ ] P1.5 Alembic: schemas core/rag/agent/auth/eval_truth/checkpoint, DB roles, grants, RLS policies. Check: upgrade/downgrade round-trip test; role-grant tests (PLAN 1.4)
- [ ] P1.6 SQLAlchemy models + role-scoped engines (`agent_ro`, `agent_rw`, `app_rw`, `ingest_rw`). Check: `agent_ro` INSERT raises; RLS tenant test
- [ ] P1.7 Synthetic relational generator with scenario injectors + `eval_truth` labels. Check: PLAN 1.2, 1.3 (checksum determinism, per-scenario counts)
- [ ] P1.8 Synthetic CARC/RARC/category reference data (paraphrased, ADR-015). Check: every denial references a known code; every category maps ≥1 skill name
- [ ] P1.9 FastAPI app: request-ID, size limit, error handlers, `/health`, `/ready`, `/metrics`, JWT auth stub + RBAC dependency. Check: API contract tests
- [ ] P1.10 structlog JSON + redaction processor. Check: canary member ID absent from captured logs
- [ ] P1.11 Makefile (`setup, db-up, db-down, migrate, seed, api, test, check, fmt`) + pre-commit. Check: each target runs
- [ ] P1.12 GitHub Actions: lint, types, unit tests, integration with pgvector service container. Check: green run (requires remote repo; else run with `act` or locally)
- [ ] P1.13 Update PLAN/TASKS/PROGRESS/DECISIONS/KNOWN_ISSUES

## Phase 2 — RAG baseline + thin E2E (outline)
Policy corpus generator · ingestion pipeline core · parsers (PyMuPDF, docx, html, md, csv/json) · provisional chunker · embedding spaces + local embedder · dense retrieval with filters · citation verifier · mock structured generation · retrieval eval v1 + baseline report · thin E2E for missing-auth.

## Phases 3–9
See PLAN.md §2. Tasks are expanded at the start of each phase.
