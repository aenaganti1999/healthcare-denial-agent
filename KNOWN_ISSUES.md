# KNOWN_ISSUES.md — Risks, conflicts, limitations, open questions

## Resolved decisions (2026-12-06)
- **Q1 → separate repo.** `git init` inside `healthcare-denial-agent/` (Phase 1, P1.1).
- **Q2 → replace `.venv`** with a uv-managed Python 3.12 venv (P1.2).
- **Q3 → Docker Compose, pgvector on :5433** (ADR-004 accepted). The user starts Docker Desktop and caps it at about 3 GB RAM.
- **Q4 → proceed with ~10 GB free (lean install).** No Docling, no second embedding model, no Ragas/DeepEval until space is freed. `make doctor` refuses heavy steps under 3 GB free. K-01 is an accepted risk.
- **Q5 → open.** It doesn't block anything: the default is `mock` plus optional Ollama `llama3.2`.

## Original open questions (kept for history)

| # | Question | Recommendation |
|---|---|---|
| Q1 | This directory is inside a git repo rooted at `~/Documents`, which tracks many unrelated personal files. Create a **separate repo** here with `git init`? | Yes. Separate repo. The parent repo will show the folder as untracked. Adding it to the parent's `.gitignore` is outside this project, so that's left to you. |
| Q2 | The existing `.venv` is Python 3.13 with only `claude` installed. OK to **replace it** with a uv-managed 3.12 venv? | Yes (ADR-002). |
| Q3 | Run pgvector via **Docker Compose on :5433** (start Docker Desktop, cap at 3 GB), or **`brew install pgvector`** into your running native PG16 (system-level change)? | Docker (ADR-004). It's reproducible and leaves native PG untouched. |
| Q4 | Disk is ~10 GB free. Can you free space to **≥15 GB** (20 GB if you want Docling)? Candidates you control: Ollama `llama3` (4.7 GB) and `medllama2` (3.8 GB) aren't needed for this project. | Free ≥5 GB before Phase 1. I won't delete anything myself. |
| Q5 | Which real LLM provider(s) will you supply keys for, if any? Everything works with `mock` and Ollama; a hosted key only matters for Phase 7 quality evals. | Optional. Anthropic is the default hosted route in `config/models.yaml`. |

## Risks

| ID | Risk | Impact | Mitigation |
|---|---|---|---|
| K-01 | Low disk (~10 GB) | Postgres/Docker write failures; can't install extras | Q4. Heavy deps are optional extras. Corpus ≤0.5 GB. Disk check in `make doctor` |
| K-02 | 8 GB RAM | OOM when running Docker + torch + Ollama + Streamlit together | Docker cap 3 GB. Lazy model loading. One cross-encoder. Ollama opt-in. Langfuse self-host excluded (ADR-003) |
| K-03 | Native Postgres on :5432 | Port clash / connecting to the wrong DB | Compose on :5433. `/ready` checks `vector` extension + schema version |
| K-04 | `.venv` replacement | Loses the `claude` package in it | Q2. Trivially reinstallable |
| K-05 | PyMuPDF is **AGPL-3.0** | Licensing constraints if the project is distributed as a service | Acceptable for a portfolio/local project. `pypdf` + `pdfplumber` (MIT) adapter as fallback behind the `PdfParser` protocol. Documented |
| K-06 | CPT (AMA) and CARC/RARC (X12) licensing | IP exposure | ADR-015: numbers + synthetic descriptors only |
| K-07 | Mock-provider evals can't measure reasoning quality | Overstated quality | Reports label mock results as mechanical. Real-provider runs need Q5 |
| K-08 | LLM-judge calibration needs human labels | Judge metrics unusable without them | 30-item labelling task for the user (EVALUATION §2.4). Uncalibrated judges are excluded from gates |
| K-09 | Postgres FTS ≠ BM25 | Spec says "BM25 or suitable alternative" | ADR-005 evaluates both |
| K-10 | Local small LLM (llama3.2 3B) weak at structured output and tool calling | Ollama runs may fail schema validation often | Validation-retry + escalation. Measured, not hidden |
| K-11 | Synthetic data realism | Eval results may not transfer to real operations | Stated limitation in every report |
| K-12 | GitHub Actions requires a remote repo | CI can't be verified without one | Q1. Run the workflow locally via Make targets until a remote exists. Creating a remote is your call |
| K-13 | LangGraph checkpoint library API drift | Breakage on upgrade | Pinned in `uv.lock`. Checkpoint recovery tests guard upgrades |

## Spec tensions resolved (see DECISIONS.md)
- "Avoid unnecessary infra" vs mandated Redis/MinIO/Langfuse → adapters + Compose profiles (ADR-003).
- Async jobs + dead-letter without a broker → Postgres queue (ADR-011).
- Agent at Phase 5 vs "minimal end-to-end first" → thin slice at end of Phase 2 (ADR-001).
- Skill scripts vs "no arbitrary execution" → scripts never executed; tools only (ADR-009).
- Spec lists DEVELOPMENT.md and RUNBOOK.md in §7 → scheduled for Phase 1 and Phase 8.

## Known limitations (by design)
- No real payer, clearinghouse or EHR integration. No claim resubmission (spec §2).
- No HIPAA compliance claim (SECURITY.md).
- Single-node local deployment. Cloud architecture is documentation only.
