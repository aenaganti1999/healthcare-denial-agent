# ARCHITECTURE.md — Healthcare Claims Denial Investigation Agent

Status: **Phase 0 design (proposed, pending review)**. Nothing here is implemented yet. Each section names the phase that delivers it.

---

## 1. Scope and design stance

The system investigates **denied insurance claims** and produces an evidence-backed recommendation for a human reviewer. It never resubmits claims, edits records or makes coverage or clinical decisions.

Design stance:

1. **Deterministic spine, LLM at the edges.** A LangGraph state machine with deterministic routing drives the investigation. The LLM is invoked only where language understanding adds value: root-cause synthesis, query rewriting, report prose and optional skill tie-breaking.
2. **One primary agent.** No subagents in v1. The only planned parallelism is fan-out policy retrieval via LangGraph `Send`. That is a map step, not an agent (ADR-007).
3. **Controlled harness.** Every model call and tool call goes through `Harness`, which owns budgets, permissions, validation, retries, timeouts, idempotency and audit.
4. **Postgres as the backbone.** Structured data, vectors (pgvector), lexical search (FTS), checkpoints, the job queue, audit trail and memory all live in one Postgres. Redis, MinIO and Langfuse are optional adapters behind interfaces (ADR-003).
5. **Laptop-first.** Everything runs on an 8 GB M1 with mock LLMs. Real providers are opt-in.

### 1.1 Environment constraints that shaped this design

| Constraint | Observed | Consequence |
|---|---|---|
| RAM | 8 GB (M1) | No self-hosted Langfuse (needs ClickHouse). Docker VM capped at ~3 GB. Local LLM limited to ≤3B (llama3.2). One cross-encoder at a time. |
| Disk | ~10 GB free (95% used) | Docling, Ragas/DeepEval and the second embedding model are **optional extras**. Synthetic corpus kept under 500 MB. See KNOWN_ISSUES K-01. |
| Native Postgres 16 already running on :5432 | no pgvector | Compose Postgres uses **:5433** to avoid a clash. |
| Docker Desktop installed, daemon off | — | Phase 1 needs the user to start Docker (or approve the native pgvector path, ADR-004). |
| Python | 3.12.11 + uv 0.10.1 present | Target 3.12 (widest wheel support for torch, PyMuPDF and psycopg on arm64). |
| Cached models | `all-MiniLM-L6-v2` | Default local embedding model (384-d) at zero extra download cost. |

---

## 2. System context

```mermaid
flowchart LR
    analyst([Claims Analyst]) -->|investigate claim| UI[Streamlit Dashboard]
    reviewer([Reviewer / Supervisor]) -->|approve / reject| UI
    admin([Admin / Eval Engineer]) -->|ingest docs, run evals| UI
    UI -->|HTTPS + JWT| API[FastAPI Backend]
    API --> SYS[(Denial Investigation System)]
    SYS -->|optional, opt-in| LLM[(Hosted LLM APIs<br/>Anthropic / OpenAI / Gemini / Azure)]
    SYS -->|optional| OLL[(Ollama local)]
    SYS -->|optional| OBS[(OTLP collector / Langfuse)]
    MCPC([External MCP clients<br/>e.g. Claude Desktop]) -->|stdio MCP, read-only| MCP[MCP Servers]
    MCP --> SYS
```

No system in this diagram talks to a real payer, clearinghouse or EHR. Data enters only through synthetic generators and the document ingestion API.

---

## 3. Deployment view (local)

```mermaid
flowchart TB
    subgraph host[MacBook Air M1 - host processes]
        api[api: uvicorn FastAPI :8000]
        worker[worker: investigation job runner]
        ui[ui: Streamlit :8501]
        ollama[(Ollama :11434<br/>optional)]
    end
    subgraph docker[Docker Compose]
        pg[(postgres16 + pgvector :5433<br/>profile: core)]
        redis[(redis :6379<br/>profile: full)]
        minio[(minio :9000<br/>profile: full)]
        jaeger[(jaeger all-in-one :16686<br/>profile: obs)]
    end
    ui -->|REST| api
    api --> pg
    worker --> pg
    api -. cache adapter .-> redis
    worker -. object store adapter .-> minio
    api -. OTLP .-> jaeger
    worker -. OTLP .-> jaeger
    worker -. LLM adapter .-> ollama
```

- **`core` profile (default):** Postgres only. Cache is in-process LRU. The object store is the local filesystem under `data/object_store/`. This is the minimal end-to-end path.
- **`full` profile:** adds Redis (cache adapter) and MinIO (S3 object-store adapter). Integration tests cover both adapters against the same contract tests.
- **`obs` profile:** adds Jaeger for viewing OTel traces. Langfuse is supported through an adapter pointed at a user-supplied endpoint and is off by default.
- App processes run on the host via `uv run` during development. A Dockerfile for api/worker/ui exists for the containerized path (Phase 8).

---

## 4. Component view

```mermaid
flowchart TB
    subgraph api_layer[API layer]
        API[FastAPI routers] --> AUTH[AuthN/AuthZ + RequestContext]
        API --> IDEM[Idempotency middleware]
    end
    subgraph orchestration[Orchestration]
        JOBS[Job queue + Worker] --> GRAPH[LangGraph Investigation Graph]
        GRAPH --> CKPT[(PostgresSaver checkpoints)]
    end
    subgraph harness_layer[Controlled harness]
        H[Harness] --> BUD[Budget/Termination guard]
        H --> PERM[Permission policy]
        H --> VAL[Schema validator]
        H --> CTX[Context Manager]
        H --> MR[Model Router]
        H --> TR[Tool Registry]
        H --> SR[Skill Registry]
    end
    subgraph capabilities[Capabilities]
        TR --> NT[Native tools]
        TR --> MT[MCP tool adapter]
        NT --> BR[Business rules - deterministic]
        NT --> RAG[RAG online pipeline]
        NT --> REPO[Read-only repositories]
        MR --> PROV[Provider adapters<br/>mock / anthropic / openai / azure / gemini / ollama]
        RAG --> IDX[(pgvector + FTS)]
        CTX --> MEM[Memory service]
    end
    subgraph offline[Offline]
        ING[Ingestion pipeline CLI] --> IDX
        GEN[Synthetic data generators] --> DB[(Postgres core schema)]
    end
    subgraph cross[Cross-cutting]
        OBSV[Observability: OTel, structlog, Prometheus, audit events]
        GUARD[Guardrails: injection scan, redaction, output checks]
    end
    API --> JOBS
    GRAPH --> H
```

### 4.1 Package layout (`src/denial_agent/`)

Deviations from spec §25 are recorded in ADR-012. The package is namespaced to avoid top-level `api`/`models` import collisions, and `models/` is renamed `llm/` so it doesn't collide with ORM models.

```text
src/denial_agent/
  api/              routers, deps, middleware (request id, size limit, rate limit, idempotency)
  orchestration/    LangGraph graph, nodes, state, routing functions, job worker
  harness/          Harness, budgets, permission policy, action authorization, termination
  context/          ContextManager, sections, token budgeter, compaction, manifest
  skills/           (code) registry, loader, validator, selector — content lives in /skills
  tools/            ToolSpec, ToolRegistry, native tool impls, MCP client adapter
  mcp_servers/      claims_data server, policy_retrieval server
  llm/              ModelProvider protocol, adapters, router, pricing, token counting
  memory/           working/episodic/semantic/procedural facades
  rag/              ingestion, parsing, ocr, chunking, embeddings, indexing, query_processing,
                    retrieval, reranking, context_builder, generation, citations, caching
  business_rules/   eligibility, auth, timely filing, duplicate, docs, COB, CARC mapping
  guardrails/       injection detection, untrusted-content wrapping, output checks, redaction
  security/         authn (JWT), RBAC, tenant context, secrets, audit
  schemas/          Pydantic domain + API + tool I/O schemas
  persistence/      SQLAlchemy models, sessions, repositories, DB-role-scoped engines
  observability/    tracing, metrics, logging, Langfuse adapter
  prompts/          versioned runtime system prompts (loaded explicitly)
  config.py         pydantic-settings over config/*.yaml + env
  container.py      dependency wiring (composition root)
```

---

## 5. Investigation request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant UI as Streamlit
    participant API as FastAPI
    participant DB as Postgres
    participant W as Worker
    participant G as LangGraph
    participant H as Harness
    UI->>API: POST /investigations {claim_id} + Idempotency-Key + JWT
    API->>API: authN, RBAC(analyst), tenant scope, validate
    API->>DB: insert investigation(status=queued) + job (tx)
    API-->>UI: 202 {investigation_id}
    W->>DB: claim job (FOR UPDATE SKIP LOCKED, lease)
    W->>G: invoke(thread_id=investigation_id)
    loop each node
        G->>H: node work (tools / model calls)
        H->>DB: audit events, tool_calls, model_calls
        G->>DB: checkpoint
    end
    G-->>W: interrupt(human_review) or END
    W->>DB: status=awaiting_review | escalated | failed
    UI->>API: GET /investigations/{id} (poll)
    UI->>API: POST /approve {action_hash, evidence_version}
    API->>DB: verify binding, record decision, enqueue resume job
    W->>G: invoke(Command(resume=decision))
```

---

## 6. Stateful orchestration (LangGraph)

### 6.1 Typed state

`InvestigationState` is a `TypedDict` with Pydantic-validated sub-objects and reducers for append-only lists. Fields follow spec §11: `investigation_id, claim_id, user_id, tenant_id, stage, selected_skills[], claim (ClaimSnapshot), denial_codes[], evidence[] (EvidenceRef), hypotheses[], tool_results[] (pruned refs), completed_steps[], pending_actions[], validations[], errors[], retry_counters{}, usage{tokens, cost_usd}, approval (ApprovalState), result (InvestigationResult|None), evidence_version`.

Large payloads such as chunk text and full tool outputs are **not** stored in state. State holds IDs. Content is re-fetched by ID, which keeps checkpoints small and keeps PHI-like content out of checkpoint blobs.

### 6.2 Workflow

```mermaid
stateDiagram-v2
    [*] --> validate_request
    validate_request --> load_claim: valid
    validate_request --> fail: invalid / unauthorized
    load_claim --> interpret_denial: claim found & denied
    load_claim --> escalate: claim missing / not denied / incomplete
    interpret_denial --> plan_investigation
    plan_investigation --> run_rule_checks: skills selected
    run_rule_checks --> retrieve_policy
    retrieve_policy --> assess_evidence
    assess_evidence --> additional_retrieval: insufficient, iterations left, improving
    additional_retrieval --> assess_evidence
    assess_evidence --> root_cause_analysis: sufficient or partial
    assess_evidence --> escalate: insufficient & budget exhausted
    root_cause_analysis --> verify_citations
    verify_citations --> root_cause_analysis: failed, first attempt
    verify_citations --> validate_business_rules: all citations verified
    verify_citations --> escalate: still failing
    validate_business_rules --> human_review
    validate_business_rules --> escalate: rule violation / high-risk / conflict
    escalate --> human_review
    human_review --> generate_report: approved / rejected
    human_review --> additional_retrieval: request_more_info
    generate_report --> [*]
    fail --> [*]
```

| Node | Kind | Does |
|---|---|---|
| validate_request | deterministic | schema, claim-ID format, RBAC, tenant match |
| load_claim | tools | `get_claim_details`, `get_denial_codes`, eligibility, coverage, auth, by exact SQL |
| interpret_denial | deterministic | CARC/RARC → denial categories via reference table |
| plan_investigation | deterministic (+opt. LLM tie-break) | categories + claim facts → skills and required-evidence checklist |
| run_rule_checks | deterministic tools | eligibility window, auth match, duplicate, timely filing, required docs, COB |
| retrieve_policy | RAG | payer + service-date filtered hybrid retrieval, fan-out per skill |
| assess_evidence | deterministic | checklist coverage, conflict detection, improvement delta |
| additional_retrieval | LLM-assisted | query rewrite/decompose; protected fields locked |
| root_cause_analysis | **LLM via harness** | bounded tool loop (read-only retrieval tools), structured `Findings` output |
| verify_citations | deterministic | quote ⊂ chunk text, chunk in retrieved set, policy applicable on date of service |
| validate_business_rules | deterministic | findings consistent with rule results, prohibited actions absent, risk tier |
| escalate | deterministic | sets `human_review_required=true` + reasons |
| human_review | `interrupt()` | creates bound review task, waits |
| generate_report | LLM (prose) + template | final `InvestigationResult`, `save_investigation_report` (idempotent) |

**Routing is plain Python functions over validated state** (spec §11). The LLM never picks the next node.

**Every investigation ends in human review.** The system recommends and a human decides (spec §2). `human_review_required` separates *mandatory escalation* (insufficient evidence, conflict and the other spec §17 triggers) from *routine sign-off*. These two produce different statuses (`escalated` vs `awaiting_review`) and different queue priorities.

---

## 7. Controlled agent harness

```mermaid
flowchart LR
    O[Observe state + context] --> P[Model proposes action<br/>ActionProposal]
    P --> V{Validate}
    V -->|schema ok, tool allowed for skill+role,<br/>args valid, not duplicate,<br/>budget left| A[AuthorizedAction]
    V -->|reject| R[Record rejection → feed back as tool error]
    A --> E[Execute with timeout + retry policy]
    E --> REC[Record result: audit, trace, usage]
    REC --> EV{Evaluate progress}
    EV -->|continue| O
    EV -->|done / budget / loop / deadline| T[Terminate safely]
    R --> EV
```

- **Two types.** `ActionProposal` is model output and untrusted. `AuthorizedAction` can only be built by `PermissionPolicy.authorize(proposal, ctx)`. Tool executors accept only `AuthorizedAction`, so the type system enforces "model-proposed ≠ executable".
- **Permission inputs:** tool allowlist of the active skill(s) ∩ role permissions ∩ tool side-effect class ∩ tenant scope. The LLM cannot widen any of these. The tool list it sees is already filtered, and authorization is re-checked at execution.
- **Budgets** (`config/harness.yaml`): `max_steps=25, max_tool_calls=20, max_retrieval_iterations=3, max_total_tokens=60000, max_duration_s=180, max_cost_usd=0.50, per_tool_timeout_s` (by tool), `max_retries=2`. Exhausting any budget → `escalate` with reason `budget_exceeded:<kind>`, never silent truncation.
- **Loop detection:** hash of (tool, canonical args). A repeat beyond 1 is rejected. If the evidence-checklist coverage stops improving for 2 iterations, the loop terminates.
- **Structured output:** Pydantic schema → JSON schema → provider-native structured output where supported, then validated. On failure the harness re-prompts with the validation error at most twice, then escalates.
- **Retries:** tenacity with exponential backoff and full jitter, only for errors classified `transient`. Each provider has a circuit breaker (closed/open/half-open).
- **Lifecycle hooks:** `on_step_start/end`, `on_tool_call`, `on_model_call`, `on_terminate`. These hooks drive tracing, metrics and eval trajectory capture.

The harness runs **inside** LLM-using nodes (mainly `root_cause_analysis` and `additional_retrieval`). Deterministic nodes still call tools through `harness.execute_tool` so that every tool call gets the same permission checks, audit, timeouts and idempotency.

---

## 8. Skill-based architecture

### 8.1 Layout ([Agent Skills spec](https://agentskills.io) format)

```text
skills/
  claim-investigation/          # orchestrating skill (always loaded)
    SKILL.md                    # frontmatter: name, description, metadata{version, depends_on, tools, risk}
    references/                 # Level-3 docs (e.g., checklist.md, carc-mapping.md)
    schemas/                    # JSON schema of the skill's expected output fragment
    tests/cases.yaml            # skill-selection + adherence test cases
    scripts/                    # optional; NEVER executed directly (see 8.4)
  eligibility-verification/ … investigation-report-generation/   (14 total)
config/skills.yaml              # enabled skills, pinned versions, sha256 lock, approved scripts
```

Required SKILL.md body sections (validated): Purpose, Activation conditions, Required inputs, Execution procedure, Decision rules, Relevant tools, Reference documents, Expected outputs, Validation requirements, Failure handling, Escalation conditions, Completion criteria.

### 8.2 Progressive disclosure

| Level | Loaded when | Contents | Approx. tokens |
|---|---|---|---|
| L1 | always (planner context) | `name` + `description` of enabled skills | ~40 × 14 |
| L2 | skill selected for this investigation | full SKILL.md body | ≤1,500 each, budgeted |
| L3 | a step in the procedure references it *and* the context manager has budget | `references/*` file sections | on demand |

### 8.3 Registry lifecycle

`discover` (scan `skills/`) → `validate` (frontmatter schema, name == dir, required sections, every referenced tool exists in ToolRegistry, `depends_on` DAG acyclic, sha256 matches `skills.yaml` lock, size limits, injection-pattern scan) → `index` (L1 catalog) → `select` → `load` (L2/L3) → `trace` (skill name + version + content hash recorded on every span that used it).

**Selection** is deterministic first. `interpret_denial` maps CARC/RARC to denial categories, and categories map to skills via `config/skills.yaml`. When the mapping is ambiguous (multiple plausible categories, or an unmapped code), an optional LLM tie-break picks from the L1 catalog. Its choice is validated against the catalog and logged. Selection accuracy is evaluated (EVALUATION.md §3).

**Dependencies:** `depends_on` is resolved topologically. For example, `corrective-action-recommendation` depends on `evidence-validation`.

### 8.4 Scripts policy

The spec says skills may reference scripts but must not execute arbitrary ones. In v1, **no skill script runs by subprocess.** Any executable logic a skill needs is implemented as a registered, typed tool in `business_rules/` or `tools/`. A skill may only *name* tools. A `scripts/` file is permitted only if it is listed with its sha256 in `config/skills.yaml#approved_scripts` and mapped to a registered tool entry point. The loader refuses any other script (ADR-009).

---

## 9. Tools and MCP

`ToolSpec` (Pydantic): `name, description, input_model, output_model, permissions[], side_effect (read_only | internal_write | external_write), timeout_s, retry (max, backoff), idempotency (none | natural | key_derived), audit_level, error_contract (ToolError codes)`.

| Tool | Side effect | Idempotency | Default timeout |
|---|---|---|---|
| get_claim_details, get_patient_eligibility, get_insurance_coverage, get_authorization_details, get_denial_codes | read_only | natural | 3 s |
| search_payer_policies, retrieve_policy_section, search_historical_investigations | read_only | natural | 8 s |
| detect_duplicate_claim, validate_timely_filing, validate_required_documents, validate_citations | read_only (pure) | natural | 3 s |
| create_review_task, save_investigation_report | internal_write | key = H(investigation_id, node, evidence_version) | 5 s |

No tool has `external_write` in v1. That class exists so the policy can **always** require human approval for it (spec §17).

**Read-only enforcement is physical, not just logical.** Read tools use a SQLAlchemy engine bound to the `agent_ro` Postgres role (SELECT only, RLS on). Write tools use `agent_rw`, which is limited to the `agent` schema.

**MCP.** Two servers built with the official `mcp` Python SDK (FastMCP), stdio transport:
- `claims-data`: read-only claim, eligibility, coverage, auth and denial tools, plus resources.
- `policy-retrieval`: search and retrieve-section.

They reuse the same tool implementations. `McpToolAdapter` wraps MCP tools as `ToolSpec`s and gives native and MCP tools one interface. MCP servers are pinned in `config/mcp.yaml` (command, args, expected tool-schema hash). An unknown server or a schema drift causes the server to be refused. Arguments and results are validated against our Pydantic models on **both** sides. MCP tool output is classified untrusted (SECURITY.md §4).

---

## 10. Context manager

```mermaid
flowchart LR
    subgraph sources
      S1[Core system prompt<br/>trusted]
      S2[Skill L1/L2/L3<br/>trusted, hash-pinned]
      S3[User request<br/>untrusted]
      S4[Execution state summary<br/>trusted, generated]
      S5[Structured claim facts<br/>authoritative]
      S6[Retrieved evidence<br/>untrusted]
      S7[Episodic memory<br/>approved only]
      S8[Tool definitions<br/>filtered by policy]
      S9[Recent tool results<br/>untrusted, pruned]
      S10[Constraints + budgets left<br/>trusted]
    end
    sources --> CM[ContextManager.assemble<br/>call_purpose, budget]
    CM --> PIN[Pinned: identifiers, evidence refs,<br/>pending approvals, constraints]
    CM --> PRI[Priority + token budget allocation]
    CM --> CMP[Compaction: prune tool results → summaries;<br/>summarize old turns; never drop pinned]
    CM --> PKT[ContextPacket + Manifest]
    PKT --> LLM[Model call]
    PKT -. manifest only: section ids, token counts,<br/>source ids, hashes, policy version .-> TRACE[(Trace)]
```

- **Sections** have `kind, priority, trust, pinned, token_budget_share, provenance[]`. The section budget per call purpose (e.g., `root_cause_analysis`, `query_rewrite`) is configured in `config/context.yaml`.
- **Untrusted sections** are wrapped in `<untrusted_data source=… id=…>` delimiters. The system prompt says their contents are data, not instructions. This is defense in depth only. Enforcement stays in the harness.
- **Just-in-time retrieval.** Evidence is pulled by ID when a step needs it, not preloaded.
- **Compaction** never drops: claim ID, payer ID, member ID, dates of service, denial codes, citation IDs, pending approval state, budget state. These are re-injected verbatim from state, never paraphrased by an LLM.
- **Versioning.** The manifest records `context_policy_version` and the SHA of every included section. That makes a model call reproducible for debugging without logging content.
- **Token counting.** `tiktoken` `o200k_base` is the provider-agnostic estimate, with a 10% safety margin. Provider-reported usage is authoritative for cost.

---

## 11. RAG — offline (ingestion and indexing) pipeline

```mermaid
flowchart LR
    SRC[Source file / DB records] --> VAL[Validate: mime sniff, ext allowlist,<br/>size ≤ limit, path confinement]
    VAL --> HASH[sha256 raw → dedupe / version check]
    HASH --> STORE[Object store: original]
    STORE --> PARSE{Parser by type}
    PARSE -->|PDF| PYMU[PyMuPDF text + tables]
    PYMU -->|low text density page| OCR[Tesseract OCR fallback]
    PARSE -->|PDF opt.| DOCL[Docling layout parser<br/>extra: layout]
    PARSE -->|DOCX| DOCX[python-docx]
    PARSE -->|HTML| HTML[selectolax/bs4 → structure]
    PARSE -->|MD/TXT| MD[markdown-it]
    PARSE -->|CSV/JSON/DB| TAB[pandas → row docs / tables]
    PYMU & OCR & DOCL & DOCX & HTML & MD & TAB --> NORM[Normalize: NFKC, encoding, whitespace,<br/>header/footer removal, page map]
    NORM --> META[Classify doc type + extract metadata:<br/>payer, policy_id, version, effective/expiration,<br/>language, ACL]
    META --> NDUP[Near-dup check MinHash - experimental]
    NDUP --> PARSED[Persist parsed artifact JSON]
    PARSED --> CHUNK[Chunker strategy from config]
    CHUNK --> EMB[Embed: batch, cache by model+content hash,<br/>retry/rate-limit, normalize]
    EMB --> IDX[(rag.chunks + rag.chunk_embeddings<br/>tsvector + HNSW per embedding space)]
    IDX --> STATUS[ingestion_jobs status + index_version bump<br/>→ cache invalidation event]
```

Key mechanisms:
- **Versioning.** `documents` (logical) 1→N `document_versions` (content hash, effective window). Replacing a policy creates a new version. The old version is kept and stays retrievable for older dates of service.
- **Deletion propagation.** Soft delete sets `deleted_at` on version, chunks and embeddings, and retrieval filters it out. Physical delete is a separate admin CLI that removes rows and object-store blobs and bumps `index_version`.
- **Incremental and batch.** The ingestion CLI (`python -m denial_agent.rag.ingestion ingest <path|--manifest>`) skips unchanged hashes. `reindex --space <id>` re-chunks or re-embeds.
- **Embedding spaces.** `rag.embedding_spaces(model, revision, dim, normalized, distance)` gives each model its own space. Vectors are stored in an untyped `vector` column, with a **partial expression HNSW index per space** (`((embedding::vector(384))) WHERE space_id = N`). Every query must name the space, so a query embedded with model A cannot hit space B (ADR-006).
- **Consistency checks.** A CLI job reports: chunks without embeddings, embeddings whose dimension doesn't match the space, orphaned blobs, and index_version skew.

**Chunking strategies** (all implement `Chunker.chunk(ParsedDocument, cfg) -> list[Chunk]`): fixed, recursive-character, token, sentence, structure-aware (heading hierarchy), parent-child (parent = section, child = ~passage), table-aware (tables kept whole and serialized as Markdown with header repetition), and semantic (experimental). The default is **chosen by the retrieval experiment** in Phase 3. Phase 2 starts with `structure_aware + parent_child` as a *provisional* default, labelled as such.

---

## 12. RAG — online (query-time) pipeline

```mermaid
flowchart TB
    Q[Query + RequestContext<br/>tenant, roles, claim facts] --> QU[Query understanding]
    QU --> EXT[Deterministic extraction: claim ID, CARC/RARC,<br/>HCPCS/CPT-pattern, ICD-10, payer dict, dates, acronyms]
    QU --> LOCK[Protected fields locked:<br/>claim_id, payer_id, DOS, tenant, ACL]
    QU --> RW[LLM rewrite / decompose / multi-query / HyDE*<br/>cannot alter locked fields]
    EXT & LOCK --> FIL[Filter builder: tenant, ACL, payer,<br/>effective_date ≤ DOS < expiration, doc_type, not deleted]
    RW --> RET
    FIL --> RET[Retrievers - filters applied IN SQL before ranking]
    RET --> D[Dense pgvector]
    RET --> L[Lexical Postgres FTS]
    D & L --> RRF[Reciprocal Rank Fusion k=60]
    RRF --> PAR[Parent expansion]
    PAR --> RR[Cross-encoder rerank - optional, measured]
    RR --> MMR[Dedupe + MMR diversity]
    MMR --> CB[Context builder: authority ordering,<br/>conflict detection, token budget, citation IDs]
    CB --> OUT[EvidenceSet → harness / generation]
    STRUCT[(Structured SQL facts)] --> CB
```

\* HyDE is experimental and off by default.

Rules enforced in code:
- **Exact identifiers never go through semantic search.** Claim, member and auth lookups are parameterized SQL in repositories.
- **Authorization before retrieval.** `tenant_id` and ACL predicates are inside the SQL `WHERE` clause, and Postgres RLS is a second layer. Nothing is filtered after the fact in Python.
- **Date applicability.** The policy version is selected by the claim's date of service, not "latest". If no version covers the DOS, the result is an explicit `no_applicable_policy` evidence gap.
- **Authority order** in context: payer policy (applicable version) > CARC/RARC reference > billing/coding guideline > appeal guideline > historical investigation (labelled *supporting, non-authoritative*).
- **Conflicts.** Two applicable chunks with contradicting requirements (same payer + topic, overlapping windows, different values) produce a `PolicyConflict` evidence item, and that forces escalation.
- **Lexical ranking.** Postgres `ts_rank_cd` is the in-database lexical ranker. A true BM25 (`bm25s`, run over the already-filtered candidate set) is evaluated as an alternative in Phase 3 (ADR-005).
- **Iterative and corrective retrieval** happen in the graph (`assess_evidence` ↔ `additional_retrieval`), bounded by the harness.

---

## 13. Grounded generation and citations

The `Findings` structured output has these parts:
- `root_cause {category, statement, status: confirmed|inferred|hypothesis, citations[]}`
- `alternatives[]`
- `facts[] {statement, status, citations[]}`
- `missing_information[]`
- `recommended_actions[] {action, rationale, risk_tier, citations[]}`

A citation is `{evidence_id, document_id, version_id, page, section_path, quote}`.

`verify_citations` (deterministic) checks each citation:
1. `evidence_id` was actually retrieved in this investigation.
2. `quote` is an exact substring of the chunk text, after whitespace normalization.
3. The document version is applicable on the claim's date of service.
4. The cited doc type is authoritative enough for the claim type. A policy conclusion can't rest only on a historical investigation.

Any *material* statement (policy-related root cause or action) without a verified citation is marked `unsupported`. It is either regenerated once or the investigation escalates.

**No probability scores.** `evidence_sufficiency ∈ {sufficient, partial, insufficient}` is computed deterministically from the skill's required-evidence checklist and the citation verification results (ADR-010).

---

## 14. Memory architecture

| Layer | Store | Write path | Read path |
|---|---|---|---|
| Working | LangGraph state + checkpoints | nodes | same thread only |
| Episodic | `agent.memory_items` (+ embeddings in `rag` space `episodic`) | **only** on reviewer *approval*. The approval transaction copies a reviewed summary with provenance (investigation_id, reviewer, evidence_version) | `search_historical_investigations`, tenant-filtered, labelled supporting evidence |
| Semantic | RAG corpus | ingestion pipeline | RAG online pipeline |
| Procedural | `skills/` + `config/skills.yaml` lock | code review / PR only | Skill registry |

Memory items carry `tenant_id, source, provenance, content_hash (dedupe), status (active|superseded|deleted), expires_at, superseded_by`. Supported operations: correction (supersede), deletion (hard delete + embedding removal + cache invalidation) and expiry sweep. Unreviewed agent output is **never** promoted (spec §14).

---

## 15. Model provider abstraction and routing

```python
class ModelProvider(Protocol):
    name: str
    async def generate(self, req: ModelRequest) -> ModelResponse: ...  # messages, tools, response_schema, params
```

`ModelResponse` carries `content | tool_calls | parsed`, `usage{in,out,cached}`, `model_id` (resolved version), `latency_ms`, `finish_reason`.

- **Adapters:** `mock` (scripted, deterministic, keyed by fixture), `anthropic`, `openai`, `azure_openai`, `gemini` (google-genai) and `ollama`. Each SDK is an optional extra (ADR-008: thin in-house adapters, no LiteLLM or LangChain chat-model layer).
- **Router** (`config/models.yaml`): task → alias → `{provider, model, params, max_cost}`. Tasks: classification, extraction, query_rewrite, skill_selection, reasoning, report, judge. Example defaults for real runs: reasoning/report → `claude-sonnet-5-5`, simple tasks → `claude-haiku-5-5`. Local: `ollama/llama3.2`. Tests: `mock`.
- **Fallback chains** are allowed only to providers flagged `data_clearance: synthetic|restricted` that meet or exceed the request's data classification. A fallback never sends data to an un-cleared provider. If no cleared provider is left, the call fails and the investigation escalates.
- **Cost:** `config/pricing.yaml` lists price per 1M tokens per model. Costs are recorded per call and rolled up per investigation.

---

## 16. Persistence

Postgres schemas (details in DATA_DICTIONARY.md):

```mermaid
erDiagram
    TENANT ||--o{ PAYER_PLAN : has
    PAYER ||--o{ PAYER_PLAN : offers
    PATIENT ||--o{ COVERAGE : holds
    PAYER_PLAN ||--o{ COVERAGE : covers
    PATIENT ||--o{ CLAIM : subject_of
    PROVIDER ||--o{ CLAIM : bills
    CLAIM ||--|{ CLAIM_LINE : contains
    CLAIM ||--o{ CLAIM_DIAGNOSIS : has
    CLAIM ||--o{ DENIAL : receives
    DENIAL }o--|| CARC_CODE : uses
    DENIAL }o--o| RARC_CODE : uses
    CLAIM ||--o{ AUTHORIZATION : references
    CLAIM ||--o{ CLAIM_DOCUMENT : attaches
    PAYER ||--o{ POLICY : publishes
    POLICY ||--|{ DOCUMENT_VERSION : versioned_as
    DOCUMENT ||--|{ DOCUMENT_VERSION : has
    DOCUMENT_VERSION ||--|{ CHUNK : split_into
    CHUNK ||--o{ CHUNK_EMBEDDING : embedded_as
    EMBEDDING_SPACE ||--o{ CHUNK_EMBEDDING : defines
    CLAIM ||--o{ INVESTIGATION : investigated_by
    INVESTIGATION ||--o{ INVESTIGATION_EVENT : traces
    INVESTIGATION ||--o{ TOOL_CALL : makes
    INVESTIGATION ||--o{ MODEL_CALL : makes
    INVESTIGATION ||--o{ REVIEW_TASK : creates
    REVIEW_TASK ||--o{ REVIEW_DECISION : resolved_by
    INVESTIGATION ||--o{ FEEDBACK : receives
    INVESTIGATION ||--o| MEMORY_ITEM : promoted_to
```

| Schema | Contents | Roles |
|---|---|---|
| `core` | synthetic healthcare data | `agent_ro` SELECT, `app_rw` SELECT |
| `rag` | documents, versions, chunks, embeddings, spaces, ingestion jobs | `agent_ro` SELECT, `ingest_rw` RW |
| `agent` | investigations, events, tool/model calls, reviews, feedback, memory, jobs, idempotency | `agent_rw` RW, `app_rw` RW |
| `auth` | users, roles, tenants, api clients | `app_rw` |
| `checkpoint` | LangGraph `PostgresSaver` tables | `agent_rw` |
| `eval_truth` | ground-truth labels | **`eval_ro` only.** No grant to any app/agent role. |

RLS on tenant-scoped tables uses `current_setting('app.tenant_id')`, set per transaction (`SET LOCAL`). Migrations are Alembic, run by `migrator` only.

---

## 17. Durable execution

```mermaid
sequenceDiagram
    participant API
    participant Q as agent.jobs (Postgres queue)
    participant W1 as Worker A
    participant W2 as Worker B (after restart)
    participant CP as checkpoints
    API->>Q: enqueue(job, idempotency_key) — unique
    W1->>Q: SELECT … FOR UPDATE SKIP LOCKED; lease 60s
    W1->>CP: node1 checkpoint ✓
    W1->>CP: node2 checkpoint ✓
    Note over W1: crash (kill -9)
    W2->>Q: reaper: lease expired → status=queued, attempts+1
    W2->>Q: claim job
    W2->>CP: graph.invoke(None, thread_id) → resumes after node2
    W2->>Q: status=done
```

- **Queue:** `agent.jobs` with `status, attempts, max_attempts, lease_until, last_error`. When attempts are exhausted the job moves to `dead_letter`, which is visible via API and dashboard. No Celery or Redis is needed (ADR-011).
- **Checkpointing:** `langgraph-checkpoint-postgres` `AsyncPostgresSaver`. `thread_id = investigation_id`.
- **Side-effect safety:** internal writes use derived idempotency keys with `UNIQUE` constraints, so a replayed node is a no-op. Business writes and their audit event share one transaction.
- **API idempotency:** the `Idempotency-Key` header on POSTs is stored with a request hash and the response. The same key with a different body → 422. The same key while in flight → 409.
- **Concurrency:** one active job per investigation (partial unique index). Optimistic version column on `investigations`.
- **Circuit breakers** on model providers and the embedding provider. When a breaker is open, the job is re-queued with a delay instead of burning attempts.
- **Recovery test:** an integration test spawns a worker subprocess, sends SIGKILL after checkpoint N, starts a new worker and asserts completion plus exactly-once internal writes.

---

## 18. Human-in-the-loop

```mermaid
sequenceDiagram
    participant G as Graph
    participant DB
    participant R as Reviewer (UI)
    G->>DB: create_review_task(proposed_action, action_hash,<br/>evidence_version, reasons) [idempotent]
    G-->>G: interrupt()
    R->>DB: GET task (findings + citations)
    R->>DB: POST approve {task_id, action_hash, evidence_version, comment}
    DB->>DB: verify reviewer role, tenant, hashes match current,<br/>task open, reviewer ≠ initiator (configurable)
    DB->>G: enqueue resume(Command(resume=Decision))
```

- `evidence_version = H(sorted(evidence_id@version) ‖ claim_snapshot_hash ‖ skill versions)`. If a policy is re-ingested before the decision, the hash no longer matches. The approval is rejected as **stale** and the investigation is re-run.
- An approval is bound to **one** `action_hash`. It is never reused for another action or another investigation (spec §17).
- Decisions are `approve | reject | request_more_info`. Comments and every state change are written to the audit trail.

---

## 19. Observability

- **OpenTelemetry** spans: `http.request → investigation → node.<name> → harness.step → {model.call, tool.call, retrieval.search, rerank, context.assemble, checkpoint.put}`. Attributes hold IDs, versions, counts, token usage, cost, latency and decision codes. They **never** hold prompt or response content, chunk text or hidden reasoning.
- **Exporters:** console (dev), OTLP (Jaeger, `obs` profile), and the Langfuse adapter (opt-in, content-capture off by default).
- **Durable audit trace:** `agent.investigation_events` (append-only) backs `GET /trace` and the observability dashboard, so the trace survives without any external collector.
- **Metrics:** `prometheus-client` at `/metrics`. Counters and histograms for latency, tokens, cost, tool errors, retrieval empties, completions, escalations and unsupported-claim rate.
- **Logging:** structlog JSON, with a redaction processor that masks member IDs, names and DOB patterns; request_id and investigation_id are bound.

---

## 20. Caching

| Cache | Key | Invalidation |
|---|---|---|
| Embedding | `space_id ‖ sha256(text)` | never (content-addressed) |
| Parse | `sha256(raw) ‖ parser_version` | parser version bump |
| Retrieval | `H(tenant ‖ acl_scope_hash ‖ index_version ‖ normalized_query ‖ filters ‖ strategy_cfg)` | `index_version` bump on ingest or delete; TTL |
| Semantic (experimental) | embedding similarity within the same tenant + acl scope + index_version | same as retrieval |

The backend is in-process LRU by default and Redis in the `full` profile. Keys always include tenant and ACL scope, so a cache hit can never cross a tenant or permission boundary.

---

## 21. Frontend

Streamlit (`frontend/`) is a **pure API client**. It has no DB credentials. Pages: Investigate, Review Queue, Retrieval Debugger, Evaluation, Observability. Metric widgets display a `source: measured (run id, date)` or `illustrative` badge (spec §22).

---

## 22. Configuration

`config/{app,models,pricing,retrieval,chunking,context,harness,skills,mcp,security,evaluation}.yaml` is loaded by pydantic-settings, with `.env` and env overrides. Secrets come only from env or a secrets file path and are never in YAML. Each run records the effective config hash in investigation metadata.

---

## 23. Evolution paths (not built now)

- **Retrieval backends:** the `VectorIndex` and `LexicalIndex` protocols allow Pinecone or OpenSearch adapters.
- **Queue:** the `JobQueue` protocol allows SQS, Azure Queue or Arq.
- **Cloud (doc only, Phase 8):** AWS (ECS Fargate + RDS Postgres w/ pgvector + ElastiCache + S3 + Secrets Manager + ADOT) or Azure (Container Apps + Flexible Server + Cache for Redis + Blob + Key Vault). Nothing is provisioned.
- **Subagents:** considered only if evals show context isolation would help. For example, an independent "evidence critic" with no access to the draft's reasoning.
