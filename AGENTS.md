# AGENTS.md — Repository instructions for coding agents

This file covers **building** the repository. It does **not** cover the runtime investigation agent: that agent's instructions are `skills/*/SKILL.md` and `src/denial_agent/prompts/`, and the application loads them explicitly. Never assume the runtime LLM reads any repo Markdown.

## Navigation

| Need | Read |
|---|---|
| Requirements (authoritative) | [PROJECT_SPEC.md](PROJECT_SPEC.md) |
| System design, diagrams, component contracts | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Phases + acceptance criteria | [PLAN.md](PLAN.md) |
| Concrete next tasks | [TASKS.md](TASKS.md) |
| Current state / session resume | [PROGRESS.md](PROGRESS.md) |
| Architecture Decision Records | [DECISIONS.md](DECISIONS.md) |
| Threat model, security controls | [SECURITY.md](SECURITY.md) |
| Metrics, datasets, eval protocol | [EVALUATION.md](EVALUATION.md) |
| Tables, columns, code systems, enums | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) |
| Known limitations, open risks | [KNOWN_ISSUES.md](KNOWN_ISSUES.md) |

## Workflow (every task)

1. Read PROGRESS.md and TASKS.md, and pick the smallest independently testable task.
2. Write its acceptance criteria in TASKS.md before coding.
3. Implement with type hints and tests. Run `make check` (lint + types + unit tests) before marking anything done.
4. Update PROGRESS.md. Add an ADR to DECISIONS.md for any non-obvious choice. Record limitations in KNOWN_ISSUES.md.
5. At the end of each phase, update PLAN/TASKS/PROGRESS/DECISIONS/KNOWN_ISSUES.

## Hard rules

- **Synthetic data only.** No real PHI, no real payer policy text, no CPT descriptors (AMA-licensed). See DATA_DICTIONARY.md §Licensing.
- **Never fabricate results.** Eval numbers come only from committed, reproducible runs in `evals/reports/`.
- **Enforce constraints in code, not prompts.** Permissions, tenant filters, budgets and routing are deterministic code paths.
- **The LLM proposes and the harness disposes.** No model output reaches a DB, filesystem, shell or network call without passing through `harness.authorize()`.
- **Ground-truth labels** (`eval_truth` schema) must never be readable by the agent's DB role or included in agent inputs.
- Stay inside this directory. No system-level installs, no paid infrastructure, no destructive git or DB commands without explicit user approval.
- Never commit secrets. `.env` is git-ignored. `.env.example` holds placeholders only.
- Do not mark a feature implemented unless a test exercises it. Label every feature *implemented*, *experimental*, *optional* or *future*.

## Conventions

- Python 3.12, `uv` for env and lockfile, package at `src/denial_agent/`.
- `ruff` (format + lint), `mypy --strict` on `src/`, `pytest` (markers: `unit`, `integration`, `e2e`, `security`, `live_llm`).
- Tests default to `MockModelProvider`. Real providers only under `-m live_llm`.
- Interfaces are `typing.Protocol`, wired in `src/denial_agent/container.py`. Never import concrete adapters from business logic.
- Config lives in `config/*.yaml` with env overrides (`DENIAL_AGENT__SECTION__KEY`). No literals for thresholds or model names in code.
