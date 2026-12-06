# DECISIONS.md — Architecture Decision Records

Format: Context → Decision → Consequences → Status. ADRs are append-only. A superseded ADR stays here and is marked superseded. **The user approved the Phase 0 architecture on 2026-12-06, so all "Proposed" ADRs below are accepted for implementation.** They will be revisited only if phase evidence contradicts them. From Phase 1 they will be mirrored into `docs/adr/NNNN-*.md`.

| ADR | Title | Status |
|---|---|---|
| 001 | Thin end-to-end slice at end of Phase 2 | Proposed |
| 002 | Python 3.12 + uv, src layout package `denial_agent` | Proposed |
| 003 | Postgres as the backbone; Redis, MinIO and Langfuse are optional adapters | Proposed |
| 004 | pgvector via Docker Compose on :5433 (native path as fallback) | Accepted 2026-12-06 |
| 005 | Postgres FTS as default lexical; BM25 evaluated, not assumed | Proposed |
| 006 | Embedding spaces with partial HNSW indexes on untyped `vector` | Proposed |
| 007 | Single primary agent; no subagents in v1 | Proposed |
| 008 | Thin in-house LLM provider adapters (no LiteLLM / LangChain models) | Proposed |
| 009 | Skill scripts never executed directly; logic lives in registered tools | Proposed |
| 010 | Categorical evidence sufficiency instead of LLM confidence scores | Proposed |
| 011 | Postgres-backed job queue (SKIP LOCKED) instead of Celery/Arq | Proposed |
| 012 | Repository structure deviations from spec §25 | Proposed |
| 013 | Deterministic routing and deterministic-first skill selection | Proposed |
| 014 | Physical read-only DB role for agent tools; ground truth in separate schema | Proposed |
| 015 | Synthetic code-set policy (CPT, CARC/RARC licensing) | Proposed |
| 016 | Every investigation ends in human review | Proposed |

---

### ADR-001 Thin end-to-end slice at end of Phase 2
**Context.** Spec §26 delivers the agent in Phase 5. The user asked for "minimal end-to-end first, then progressively advanced". Integration risk is highest where RAG, data and agent meet.
**Decision.** Phase 2 ends with a linear, non-LangGraph pipeline that investigates *missing prior authorization* end to end (API → SQL facts → rule check → retrieval → mock structured generation → citation verification → stored result). Phase 5 replaces the pipeline with the graph and keeps the same API contract and tests.
**Consequences.** Some Phase 2 glue code is thrown away. In return, the API, schemas and eval harness are proven early.

### ADR-002 Python 3.12 + uv
**Context.** The machine has 3.11, 3.12.11 and 3.13.5. torch, PyMuPDF, psycopg[binary] and Docling all have mature arm64 wheels on 3.12. The existing `.venv` is 3.13 with only `claude` installed.
**Decision.** Python 3.12, `uv` with a committed `uv.lock`, package `src/denial_agent`. Heavy capabilities are extras: `layout`, `ocr`, `llm-anthropic`, `llm-openai`, `llm-gemini`, `llm-azure`, `ui`, `obs-langfuse`, `eval-extra`.
**Consequences.** The existing `.venv` must be recreated, which needs user OK (KNOWN_ISSUES K-04).

### ADR-003 Postgres as backbone
**Context.** The spec mandates Redis, MinIO and Langfuse, and also says to avoid unnecessary infrastructure. The machine has 8 GB RAM. Self-hosted Langfuse v3 needs ClickHouse + Redis + S3 + worker, which is not viable here.
**Decision.** Postgres holds relational data, vectors, FTS, checkpoints, job queue, audit trace and memory. `CacheBackend`, `ObjectStore` and `TraceExporter` are protocols. The defaults are in-process LRU, local filesystem and console/OTLP. Redis and MinIO adapters run in Compose profile `full` and pass the same contract tests. The Langfuse adapter targets a user-provided endpoint and is off by default.
**Consequences.** The minimal setup is one container. Spec technologies are still implemented and tested, but they are not on the critical path.

### ADR-004 pgvector provisioning
**Context.** Native Postgres 16.8 is running on :5432 without pgvector. Docker Desktop is installed but not running. Installing pgvector through brew is a system-level change.
**Decision (proposed).** Use the `pgvector/pgvector:pg16` image via Compose on **:5433**. This is reproducible, matches CI service containers, and leaves the user's native Postgres untouched. Fallback: `brew install pgvector` into native PG16 (saves ~1.5 GB RAM of Docker VM) **only with explicit approval**.
**Consequences.** Docker Desktop memory should be capped at about 3 GB.

### ADR-005 Lexical retrieval
**Decision.** Postgres FTS (`tsvector` generated column, GIN, `ts_rank_cd`). Its advantage is that ACL, tenant and date filters run in the same SQL statement. `bm25s` over the SQL-filtered candidate set is an experimental comparison. The winner is set by the Phase 3 report.

### ADR-006 Embedding spaces
**Context.** Vectors from incompatible models must never be mixed silently (spec §8.4).
**Decision.** `rag.embedding_spaces` registry. `chunk_embeddings.embedding` is untyped `vector` plus `space_id`. Each space gets a partial expression HNSW index `((embedding::vector(dim))) WHERE space_id = N`. The retriever API requires a `space_id`, and the query embedder is resolved from that same space. A CHECK trigger validates `vector_dims(embedding) = space.dim`.
**Consequences.** One table can hold several models for comparison, and cross-space contamination is impossible by construction.

### ADR-007 Single primary agent
**Decision.** One investigation agent. Skills and tools give specialisation. Parallel policy retrieval uses LangGraph `Send` fan-out (a map step, not an agent). Subagents will be revisited only if evals show a need for context isolation, for example an independent evidence critic.

### ADR-008 Provider adapters
**Context.** We need five providers plus mock, structured output, tool calling, exact usage and cost accounting, and data-clearance-aware fallback.
**Decision.** A thin `ModelProvider` protocol, with one adapter per official SDK, each as an optional extra. LiteLLM and LangChain chat models are not used. That means fewer transitive dependencies, explicit control over fallback rules, and no hidden retries. LangGraph is used without LangChain model wrappers.
**Consequences.** We maintain about 6 small adapters, each covered by contract tests and opt-in live tests.

### ADR-009 Skill scripts
**Decision.** No subprocess execution of skill scripts. Skills reference tools by name. Scripts are permitted only if they are hash-pinned in `config/skills.yaml#approved_scripts` and mapped to a registered tool entry point.
**Consequences.** This closes the "malicious SKILL.md triggers code execution" path entirely.

### ADR-010 Evidence sufficiency, not confidence
**Decision.** `evidence_sufficiency ∈ {sufficient, partial, insufficient}` is computed from the skill's required-evidence checklist and citation verification. Each statement is labelled `confirmed | inferred | hypothesis | missing`. No numeric LLM confidence is shown.

### ADR-011 Job queue
**Decision.** `agent.jobs` table with `FOR UPDATE SKIP LOCKED`, leases, a reaper, max_attempts and `dead_letter`. A separate worker process runs jobs. A `JobQueue` protocol allows swapping in Arq or SQS later.

### ADR-012 Repository structure deviations
- Code lives in `src/denial_agent/<module>` instead of `src/<module>`, to avoid top-level import collisions.
- `models/` → `llm/` (LLM providers), and ORM models live in `persistence/`.
- Added: `config/{harness,context,mcp,pricing,chunking}.yaml`, `src/denial_agent/prompts/`, and an `eval_truth` DB schema.

### ADR-013 Deterministic routing
**Decision.** All graph edges are Python functions over validated state. Skill selection uses the CARC/RARC → category → skill table first. An LLM tie-break runs only when the mapping is ambiguous, is validated against the catalog, and is evaluated.

### ADR-014 Physical least privilege
**Decision.** DB roles `migrator`, `app_rw`, `agent_ro`, `agent_rw`, `ingest_rw`, `eval_ro`. Investigation read tools use the `agent_ro` engine. RLS is on every tenant-scoped table. Ground truth lives in `eval_truth`, with no grant to app or agent roles.

### ADR-015 Synthetic code sets
**Context.** CPT descriptors are AMA-copyrighted. The CARC/RARC lists are maintained by X12 and their reuse terms are unclear. ICD-10-CM and HCPCS Level II are US-government public domain.
**Decision.** Use ICD-10-CM and HCPCS Level II codes as published. For CPT, use code numbers only with **synthetic** short descriptors. For CARC/RARC, use code numbers with paraphrased synthetic descriptions, labelled "synthetic paraphrase, not the official X12 text". All payer policies are fictional, under fictional payer names, and watermarked.

### ADR-016 Mandatory human sign-off
**Decision.** Every investigation terminates in a review task. `human_review_required=true` means *mandatory escalation* (status `escalated`, priority high). Otherwise the result is routine sign-off (status `awaiting_review`). Only approved investigations count as "resolved" and become episodic memory.
