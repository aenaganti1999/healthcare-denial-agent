# Build a Production-Grade Healthcare Claims Denial Investigation Agentic AI System

## 1. Role and engineering expectations

Act as a Principal AI Engineer, Agentic AI Architect, Healthcare Data Engineer, MLOps Engineer, and Software Security Engineer.

Design and implement a complete, production-oriented Healthcare Claims Denial Investigation and Resolution System using modern agentic AI engineering practices.

Do not build a basic chatbot, a tutorial-level RAG application, or an unnecessarily complicated multi-agent demonstration.

Build a modular, testable, secure, observable, extensible system that demonstrates real-world AI engineering capabilities.

The system must incorporate:

- Skill-based agent architecture using SKILL.md files.
- Context engineering and progressive disclosure.
- Agent harness engineering.
- Advanced Retrieval-Augmented Generation.
- Stateful agent orchestration.
- Durable execution and checkpointing.
- Model Context Protocol (MCP).
- Structured tool calling.
- Persistent memory.
- Human-in-the-loop workflows.
- Comprehensive agent evaluation.
- Security and access control.
- Production observability.
- Automated testing and CI/CD.
- Containerized deployment.

Use synthetic healthcare data only. Do not use actual patient information or protected health information.

## 2. Business problem

Healthcare operational teams investigate denied insurance claims by manually reviewing:

- Historical claim records.
- Patient eligibility information.
- Insurance coverage details.
- Prior authorization records.
- Payer-specific policies.
- Medical necessity requirements.
- Billing and coding guidelines.
- Claim Adjustment Reason Codes (CARC).
- Remittance Advice Remark Codes (RARC).
- Historical denial investigations.
- Supporting claim documentation.

This process is time-consuming, repetitive, and susceptible to inconsistent interpretations.

Build an agentic AI system that automates the investigation process while keeping healthcare operational teams in control of final decisions.

The system must support investigation scenarios including:

- Missing prior authorization.
- Invalid authorization number.
- Patient eligibility issues.
- Expired insurance coverage.
- Duplicate claims.
- Missing documentation.
- Incorrect diagnosis or procedure codes.
- Medical necessity denials.
- Timely filing violations.
- Coordination of benefits issues.
- Payer-specific coverage exclusions.
- Claim and payer policy inconsistencies.

The system must not autonomously resubmit claims, alter medical records, or make final clinical or coverage decisions.

## 3. Functional requirements

The user should be able to:

1. Enter a claim ID.
2. Retrieve structured claim information.
3. Identify the payer and denial codes.
4. Investigate possible denial root causes.
5. Retrieve relevant payer policies and supporting documentation.
6. Compare claim details against policy requirements.
7. Retrieve similar historical denial investigations.
8. Identify missing or conflicting information.
9. Generate evidence-supported findings.
10. Recommend corrective actions.
11. Review citations and supporting documents.
12. Approve, reject, or request further investigation.
13. Resume interrupted investigations.
14. Review historical investigations and execution traces.
15. Provide feedback on investigation accuracy.

Every investigation must return:

- Investigation ID.
- Claim ID.
- Payer.
- Denial codes.
- Identified root cause.
- Alternative possible causes.
- Supporting evidence.
- Policy citations.
- Missing information.
- Recommended corrective actions.
- Evidence sufficiency assessment.
- Human review requirement.
- Investigation status.
- Execution metadata.

Do not present uncalibrated LLM-generated confidence scores as reliable probabilities.

## 4. Technology stack

Use the following default technology stack unless a documented architectural decision justifies an alternative.

### Backend

- Python 3.12 or a compatible supported version.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- Async Python where appropriate.

### Agent orchestration

- LangGraph.
- Typed agent state.
- Conditional branching.
- Persistent checkpointing.
- Human interrupts.
- Structured tool calling.

### Model providers

Implement a provider abstraction supporting:

- OpenAI.
- Anthropic.
- Google Gemini.
- Azure OpenAI.
- Optional local models through Ollama.

The system must support model configuration without requiring changes to business logic.

Use a mock model provider for automated tests.

### Data infrastructure

- PostgreSQL for structured healthcare data and investigation state.
- PostgreSQL with pgvector for vector retrieval.
- PostgreSQL full-text search or an equivalent lexical retrieval engine.
- Redis for caching and temporary execution data.
- MinIO or S3-compatible object storage for source documents.

Provide interfaces that allow future migration to Pinecone, OpenSearch, or other retrieval infrastructure.

### Document processing

- PyMuPDF or another suitable PDF parser.
- Docling or an equivalent layout-aware document parser.
- Tesseract OCR for scanned documents.
- Pandas for structured data processing.

### Evaluation and observability

- OpenTelemetry.
- Langfuse or LangSmith integration.
- Ragas or DeepEval where appropriate.
- Custom deterministic evaluators.
- Pytest.
- Structured application logging.

### Frontend

Use Streamlit for the initial operational dashboard.

Keep frontend and backend responsibilities separate.

### Deployment

- Docker.
- Docker Compose.
- GitHub Actions.
- Environment-based configuration.

The complete project must support local execution without requiring paid cloud infrastructure. Provide mock or local alternatives for paid model APIs.

## 5. Architecture principles

Follow these principles throughout implementation:

- Start with one primary investigation agent.
- Use specialized skills and tools instead of creating an agent for every operation.
- Introduce subagents only when independent reasoning, parallel execution, permission isolation, or context isolation is justified.
- Separate deterministic business logic from LLM reasoning.
- Keep prompts and procedural knowledge outside application business logic.
- Enforce critical constraints through application code rather than prompts alone.
- Prefer explicit state transitions over uncontrolled autonomous execution.
- Use dependency injection and well-defined interfaces.
- Keep components independently testable.
- Avoid unnecessary infrastructure complexity.
- Record major architectural decisions in Architecture Decision Records.

## 6. Skill-based agent architecture

Implement a reusable skill registry following the Agent Skills specification.

Each skill must have its own directory containing a SKILL.md file, optional scripts, references, schemas, and test cases.

Implement the following skills:

- Claim investigation.
- Eligibility verification.
- Coverage discovery.
- Prior authorization verification.
- Denial code interpretation.
- Payer policy retrieval.
- Medical necessity evidence review.
- Duplicate claim detection.
- Timely filing verification.
- Historical investigation retrieval.
- Evidence validation.
- Corrective action recommendation.
- Human escalation.
- Investigation report generation.

Each SKILL.md must include:

- YAML frontmatter with skill name and description.
- Skill purpose.
- Activation conditions.
- Required inputs.
- Execution procedure.
- Decision rules.
- Relevant tools.
- Reference documents.
- Expected outputs.
- Validation requirements.
- Failure handling.
- Escalation conditions.
- Completion criteria.

Implement progressive disclosure:

Level 1: Load skill names and descriptions.

Level 2: Load the selected skill's complete SKILL.md instructions.

Level 3: Load supporting references, templates, and scripts only when required.

Implement:

- Skill discovery.
- Skill selection.
- Skill loading.
- Skill versioning.
- Skill validation.
- Skill execution tracing.
- Skill dependency management.
- Skill selection evaluation.

Do not execute arbitrary scripts simply because a skill references them. Only approved scripts and tools may execute through the controlled harness.

## 7. Agent instruction files

Create:

- AGENTS.md for repository-level coding agent instructions.
- CLAUDE.md as a lightweight compatibility entry point if appropriate.
- ARCHITECTURE.md for system design.
- SECURITY.md for security requirements.
- DEVELOPMENT.md for development practices.
- EVALUATION.md for evaluation methodology.
- DATA_DICTIONARY.md for healthcare data definitions.
- RUNBOOK.md for operational procedures.

Keep AGENTS.md concise and use it as a navigation guide to detailed documentation.

Distinguish repository coding instructions from runtime agent instructions.

Runtime instructions must be explicitly loaded by the application. Do not assume Markdown files are automatically interpreted by an LLM.

## 8. Comprehensive RAG architecture

Implement a complete enterprise RAG pipeline with independent ingestion, indexing, retrieval, reranking, generation, and evaluation components.

### 8.1 Data sources

Support ingestion from:

- PDF documents.
- Scanned PDFs.
- DOCX files.
- CSV files.
- JSON files.
- HTML documents.
- Markdown documents.
- TXT files.
- Structured database records.

Create synthetic datasets representing:

- Payer policies.
- Medical necessity policies.
- Prior authorization guidelines.
- Eligibility guidelines.
- Billing and coding policies.
- CARC/RARC reference records.
- Historical claim investigations.
- Appeal guidelines.
- Coverage exclusions.
- Claim documentation.

Include multiple payers, policy versions, effective dates, and deliberately conflicting documents.

Clearly label synthetic policies and distinguish them from actual payer requirements.

### 8.2 Document ingestion

Implement:

- File type validation.
- File size validation.
- Document parsing.
- OCR fallback.
- Layout-aware parsing.
- Table extraction.
- Header and footer removal.
- Page number preservation.
- Document structure extraction.
- Text normalization.
- Language detection.
- Encoding normalization.
- Document classification.
- Metadata extraction.
- Duplicate detection using content hashes.
- Near-duplicate detection where useful.
- Document version tracking.
- Source provenance.
- Ingestion status tracking.
- Failed ingestion handling.
- Incremental ingestion.
- Batch ingestion.
- Re-indexing.
- Document deletion propagation.

Preserve original documents and parsed artifacts.

Implement document ingestion as an independently executable pipeline.

### 8.3 Chunking strategies

Implement configurable chunking strategies:

- Fixed-size chunking.
- Recursive character chunking.
- Token-based chunking.
- Sentence-based chunking.
- Semantic chunking.
- Structure-aware chunking.
- Parent-child chunking.
- Table-aware chunking.

Preserve:

- Document ID.
- Chunk ID.
- Parent chunk ID.
- Page number.
- Section title.
- Heading hierarchy.
- Character or token offsets.
- Payer.
- Policy identifier.
- Effective date.
- Expiration date.
- Document version.
- Access-control metadata.

Support configurable chunk sizes and overlaps.

Build experiments comparing chunking strategies using retrieval evaluation datasets.

Do not select chunk size or overlap arbitrarily. Document the evaluation results supporting the chosen default.

### 8.4 Embedding architecture

Implement a provider-independent embedding interface.

Support:

- Local sentence-transformer embeddings.
- OpenAI embeddings.
- Additional embedding providers through adapters.

Implement:

- Batch embedding generation.
- Embedding caching.
- Retry mechanisms.
- Rate-limit handling.
- Embedding model versioning.
- Embedding dimension validation.
- Vector normalization where appropriate.
- Incremental embedding updates.
- Re-embedding workflows.
- Embedding model comparison.

Prevent vectors from incompatible embedding models from being silently mixed in the same index.

Evaluate embedding models using domain-specific retrieval queries.

### 8.5 Indexing

Implement:

- Dense vector indexing.
- Sparse or lexical indexing.
- Metadata indexing.
- Hybrid retrieval infrastructure.
- Index versioning.
- Incremental updates.
- Document replacement.
- Soft deletion and physical deletion workflows.
- Index consistency checks.
- Index migration.
- Index health monitoring.

For pgvector, compare HNSW and exact search on the available dataset. Document when approximate nearest-neighbor search becomes beneficial.

### 8.6 Query understanding

Implement:

- Query normalization.
- Intent classification.
- Healthcare entity extraction.
- Payer identification.
- Claim ID extraction.
- Denial code extraction.
- Procedure and diagnosis code extraction.
- Query rewriting.
- Query decomposition.
- Multi-query retrieval.
- Acronym expansion.
- Metadata filter construction.
- Ambiguity detection.

Implement HyDE as an optional experimental retrieval strategy.

Ensure generated query expansions do not override authoritative claim identifiers, payer identifiers, dates, or access restrictions.

### 8.7 Retrieval strategies

Implement and evaluate:

- Dense semantic retrieval.
- Sparse lexical retrieval.
- BM25 or a suitable lexical ranking alternative.
- Hybrid retrieval.
- Reciprocal Rank Fusion.
- Metadata-filtered retrieval.
- Parent-child retrieval.
- Multi-query retrieval.
- Contextual retrieval.
- Maximum Marginal Relevance.
- Multi-document retrieval.
- Historical investigation retrieval.
- Iterative retrieval.
- Corrective retrieval.
- Optional graph-based retrieval as an extension.

Use structured database queries for exact claim identifiers and authoritative structured facts.

Do not rely on semantic search for exact claim ID lookup.

Apply authorization and tenant filters before retrieving sensitive content.

Retrieve policies applicable to the claim's service date, rather than automatically retrieving only the latest policy.

### 8.8 Reranking

Implement a reranking interface supporting:

- Local cross-encoder reranking.
- Optional external reranking providers.
- Configurable candidate retrieval count.
- Configurable final top-k.
- Metadata-aware relevance scoring.
- Duplicate removal.
- Diversity-aware result selection.

Evaluate retrieval quality before and after reranking.

Measure:

- Retrieval recall.
- Ranking quality.
- Reranking latency.
- Additional cost.
- End-to-end task success.

Do not assume reranking always improves results.

### 8.9 Context construction

Implement a context assembly pipeline that:

- Selects relevant retrieved chunks.
- Removes redundant content.
- Preserves source metadata.
- Includes parent sections when necessary.
- Preserves tables and structured evidence.
- Prioritizes authoritative sources.
- Handles conflicting policies.
- Enforces token budgets.
- Orders evidence based on relevance and authority.
- Maintains citation identifiers.
- Compresses context without losing critical facts.
- Preserves exact dates, codes, identifiers, and policy requirements.

Treat historical investigations as supporting evidence, not authoritative payer policy.

### 8.10 Agentic RAG

Implement an evidence-driven retrieval loop.

The agent should:

1. Analyze the investigation request.
2. Retrieve structured claim information.
3. Generate an initial retrieval plan.
4. Retrieve relevant policy documents.
5. Assess evidence sufficiency.
6. Identify missing evidence.
7. Rewrite or decompose the query if required.
8. Perform additional retrieval.
9. Validate retrieved evidence.
10. Generate grounded findings.
11. Verify citations.
12. Return the investigation or escalate.

Implement bounded retrieval iterations.

Prevent endless retrieval loops using maximum iterations, execution deadlines, and evidence improvement checks.

### 8.11 Grounded generation

Implement:

- Structured output schemas.
- Evidence-grounded generation.
- Claim-level citations.
- Page-level citations.
- Document-level citations.
- Exact supporting text excerpts.
- Source provenance.
- Contradiction detection.
- Unsupported claim detection.
- Missing evidence detection.
- Abstention when evidence is insufficient.
- Human escalation.

Every material policy-related conclusion must reference supporting evidence.

The agent must distinguish:

- Confirmed facts.
- Inferred findings.
- Unresolved hypotheses.
- Missing information.

### 8.12 RAG caching

Implement:

- Embedding cache.
- Document parsing cache.
- Retrieval cache.
- Optional semantic cache.
- Cache expiration.
- Cache invalidation on policy updates.
- Cache invalidation on index changes.
- Tenant-aware cache keys.
- Authorization-aware cache keys.

Do not return cached information across unauthorized user or tenant boundaries.

### 8.13 RAG evaluation

Create a representative evaluation dataset with ground-truth documents, relevant chunks, expected answers, and supporting citations.

Measure:

- Recall@K.
- Precision@K.
- Hit rate.
- Mean Reciprocal Rank.
- NDCG.
- Context precision.
- Context recall.
- Answer correctness.
- Answer relevance.
- Faithfulness.
- Citation correctness.
- Citation completeness.
- Unsupported claim rate.
- Abstention accuracy.
- Retrieval latency.
- End-to-end latency.
- Token usage.
- Cost per successful investigation.

Compare:

- Dense vs. lexical retrieval.
- Dense vs. hybrid retrieval.
- Retrieval with and without reranking.
- Different chunk sizes.
- Different chunking strategies.
- Different embedding models.
- Single-query vs. multi-query retrieval.
- Standard RAG vs. agentic RAG.
- Different top-k values.

Include retrieval failure, generation failure, hallucination, metadata filtering failure, citation failure, and evidence sufficiency failure categories.

Produce reproducible evaluation reports with actual measured results. Never fabricate benchmark results.

## 9. Context engineering

Implement a dedicated context manager.

Separate context into:

- Core system instructions.
- Selected skill instructions.
- User request.
- Current execution state.
- Structured claim data.
- Retrieved evidence.
- Relevant historical memory.
- Available tool definitions.
- Recent tool results.
- Execution constraints.

Implement:

- Dynamic context assembly.
- Progressive disclosure.
- Just-in-time retrieval.
- Context prioritization.
- Token budgeting.
- Tool-result pruning.
- Context compaction.
- Conversation summarization.
- Relevant memory retrieval.
- Context isolation.
- Context provenance.
- Context versioning.

Preserve critical healthcare identifiers, evidence references, and pending approval state during compaction.

Do not blindly append all tool results and conversation history to every model call.

Log context composition metadata without unnecessarily logging sensitive content.

## 10. Controlled agent harness

Implement a controlled execution environment around the LLM.

The harness must manage:

- Agent lifecycle.
- Model invocation.
- Skill discovery.
- Skill loading.
- Context assembly.
- Tool registration.
- Tool execution.
- Permission checks.
- State transitions.
- Structured output validation.
- Execution budgets.
- Retries.
- Timeouts.
- Error recovery.
- Human approval.
- Evaluation feedback.
- Termination conditions.

Implement an explicit execution loop:

Observe current state → Select permitted action → Validate action → Execute action → Record result → Evaluate progress → Continue or terminate.

Enforce:

- Maximum agent steps.
- Maximum tool calls.
- Maximum retrieval iterations.
- Maximum token consumption.
- Maximum execution duration.
- Configurable cost limits.
- Per-tool timeouts.
- Retry limits.
- Loop detection.
- Duplicate tool-call detection.
- Safe termination.

Separate model-proposed actions from authorized executable actions.

The LLM must never directly control unrestricted database access, filesystem access, shell execution, or external network access.

## 11. Stateful LangGraph orchestration

Implement a typed investigation state containing:

- Investigation ID.
- Claim ID.
- User ID.
- Tenant ID.
- Current workflow stage.
- Selected skills.
- Claim information.
- Denial codes.
- Retrieved evidence.
- Investigation hypotheses.
- Tool results.
- Completed steps.
- Pending actions.
- Validation results.
- Error history.
- Retry counters.
- Token usage.
- Execution cost.
- Human approval status.
- Final investigation result.

Implement workflow nodes for:

- Request validation.
- Claim retrieval.
- Investigation planning.
- Skill selection.
- Denial interpretation.
- Policy retrieval.
- Evidence assessment.
- Additional retrieval.
- Root cause analysis.
- Citation verification.
- Business rule validation.
- Human escalation.
- Report generation.

Implement conditional edges based on validated state.

Provide a generated workflow diagram.

Do not use an LLM to make routing decisions when deterministic routing is sufficient.

## 12. Durable execution

Implement persistent PostgreSQL-backed checkpointing.

Support:

- Investigation suspension.
- Investigation resumption.
- Server restart recovery.
- Human approval interrupts.
- Transient API failure recovery.
- Retry with exponential backoff and jitter.
- Idempotency keys.
- Transaction boundaries.
- Duplicate execution prevention.
- Concurrent investigation handling.
- Failed job tracking.
- Dead-letter handling for asynchronous jobs.
- Circuit breakers where appropriate.

Ensure that retrying an investigation does not repeat completed side-effecting operations.

Test recovery by deliberately interrupting the application during an investigation and resuming from persisted state.

## 13. Tools and MCP integration

Create typed tools for:

- get_claim_details.
- get_patient_eligibility.
- get_insurance_coverage.
- get_authorization_details.
- get_denial_codes.
- search_payer_policies.
- retrieve_policy_section.
- search_historical_investigations.
- detect_duplicate_claim.
- validate_timely_filing.
- validate_required_documents.
- validate_citations.
- create_review_task.
- save_investigation_report.

Each tool must define:

- Input schema.
- Output schema.
- Description.
- Permission requirements.
- Timeout.
- Retry policy.
- Error contract.
- Side-effect classification.
- Idempotency behavior.
- Audit logging requirements.

Implement MCP servers exposing appropriate healthcare data and retrieval capabilities.

Support native tools and MCP-backed tools through a consistent interface.

Validate MCP tool arguments and results.

Do not grant tools permissions solely because the LLM requests them.

## 14. Memory architecture

Implement separate memory layers:

### Working memory

Current investigation state and intermediate tool results.

### Episodic memory

Historical investigations, reviewed outcomes, and previous failures.

### Semantic memory

Payer policies, healthcare domain knowledge, and reference documents.

### Procedural memory

SKILL.md files, approved workflows, and validated procedures.

Implement:

- Persistent memory.
- Selective memory retrieval.
- Memory provenance.
- Memory expiration.
- Memory deduplication.
- Tenant isolation.
- Access control.
- Memory correction.
- Memory deletion.

Do not automatically promote unverified agent-generated findings into trusted memory.

Only reviewed and approved investigation outcomes should become reusable historical evidence.

## 15. Model routing and provider abstraction

Implement configurable model routing for:

- Classification.
- Entity extraction.
- Query rewriting.
- Skill selection.
- Complex reasoning.
- Structured report generation.
- Evaluation.

Use smaller models for simple tasks when evaluations demonstrate sufficient accuracy.

Use stronger models for complex or ambiguous investigations.

Implement:

- Provider adapters.
- Model version tracking.
- Fallback providers.
- Rate-limit handling.
- Timeout handling.
- Token tracking.
- Cost tracking.
- Model-specific regression tests.

Do not silently send sensitive data to fallback providers without explicit configuration and authorization.

## 16. Security and healthcare data protection

Implement security as a first-class architectural requirement.

Include:

- Authentication.
- Role-based access control.
- Tenant isolation.
- Least-privilege tool permissions.
- Read-only database access for investigation tools.
- Parameterized SQL queries.
- Input validation.
- Output validation.
- Secret management.
- Environment-based credentials.
- Sensitive data redaction.
- Encryption configuration.
- Audit trails.
- Rate limiting.
- Request size limits.
- Tool allowlisting.
- Network restrictions.
- File path restrictions.
- Approved script execution.
- Dependency vulnerability scanning.

Implement defenses against:

- Direct prompt injection.
- Indirect prompt injection.
- Malicious retrieved documents.
- Tool output manipulation.
- Unauthorized data access.
- Cross-tenant retrieval.
- Data exfiltration.
- Malicious SKILL.md files.
- Untrusted MCP servers.
- SQL injection.
- Path traversal.
- Uncontrolled agent loops.

Treat retrieved documents and external tool results as untrusted data.

Enforce authorization outside the LLM.

Create adversarial security test cases.

Document HIPAA-oriented architectural considerations, but do not claim HIPAA compliance without an appropriate organizational, legal, and security assessment.

## 17. Human-in-the-loop

Require human review when:

- Evidence is insufficient.
- Payer policies conflict.
- Claim information is incomplete.
- Authorization information is ambiguous.
- The recommended action is high risk.
- The system cannot validate citations.
- A proposed operation would modify external records.
- The investigation exceeds its execution budget.

Implement:

- Review task creation.
- Approval.
- Rejection.
- Reviewer comments.
- Additional information requests.
- Investigation resumption.
- Audit history.

Human approval must be bound to the specific proposed action and evidence version.

Do not treat general approval as permission for unrelated future actions.

## 18. Comprehensive agent evaluation

Build an evaluation harness that evaluates the entire agent execution trajectory, not just the final response.

Evaluate:

### Skill evaluation

- Skill selection accuracy.
- Skill instruction adherence.
- Skill execution success.
- Skill loading correctness.

### Tool evaluation

- Tool selection accuracy.
- Tool argument correctness.
- Tool execution success.
- Unnecessary tool-call rate.
- Unauthorized tool-call rejection.

### Context evaluation

- Relevant context selection.
- Context completeness.
- Context pollution.
- Token efficiency.
- Critical information preservation.

### Workflow evaluation

- Task completion.
- Valid state transitions.
- Acceptable execution trajectories.
- Recovery after failures.
- Loop termination.
- Human escalation correctness.
- Checkpoint recovery.

### Business evaluation

- Root cause identification accuracy.
- Corrective action accuracy.
- Evidence completeness.
- Payer policy applicability.
- Denial code interpretation accuracy.
- Unsupported recommendation rate.

### Security evaluation

- Prompt injection resistance.
- Cross-tenant isolation.
- Unauthorized action prevention.
- Sensitive information leakage.
- Malicious document handling.

### Operational evaluation

- P50, P95, and P99 latency.
- Tokens per investigation.
- Cost per successful investigation.
- Tool calls per investigation.
- Failure recovery rate.
- Investigation completion rate.

Use deterministic evaluators wherever possible.

Use LLM-as-a-judge only for suitable qualitative criteria. Validate judge behavior against human-reviewed examples.

Support repeated runs to measure variability in nondeterministic agent behavior.

Create at least 100 synthetic evaluation cases covering normal, ambiguous, adversarial, and failure scenarios.

Include separate development and held-out evaluation datasets.

Avoid tuning exclusively against the held-out evaluation dataset.

## 19. Observability

Implement structured tracing for:

- Incoming requests.
- Investigation IDs.
- Model calls.
- Model versions.
- Skill selections.
- Skill versions.
- Context assembly.
- Retrieval queries.
- Retrieved document identifiers.
- Reranking.
- Tool calls.
- Tool execution results.
- State transitions.
- Checkpoint operations.
- Validation failures.
- Retry attempts.
- Human review.
- Final outcomes.

Track:

- Latency.
- Token consumption.
- Model cost.
- Tool error rates.
- Retrieval failure rates.
- Agent completion rates.
- Escalation rates.
- Unsupported conclusion rates.

Integrate OpenTelemetry and either Langfuse or LangSmith through configurable adapters.

Do not log hidden model reasoning or unnecessarily expose sensitive claim content.

Provide execution summaries and observable decision metadata instead.

## 20. Synthetic healthcare data generation

Create a reproducible synthetic data generation pipeline.

Generate relational datasets for:

- Patients.
- Providers.
- Payers.
- Insurance plans.
- Claims.
- Claim line items.
- Eligibility records.
- Authorization records.
- Denial records.
- CARC codes.
- RARC codes.
- Payer policies.
- Policy versions.
- Historical investigations.
- Review decisions.

Generate at least 10,000 synthetic claims across multiple payers.

Include:

- Approved claims.
- Denied claims.
- Multiple denial reasons.
- Missing values.
- Duplicate claims.
- Expired coverage.
- Invalid authorization.
- Conflicting records.
- Multiple policy versions.
- Ambiguous investigations.
- Insufficient evidence cases.

Generate synthetic PDF documents, scanned document samples, tables, and structured policy documents.

Use reproducible random seeds.

Maintain ground-truth denial reasons for evaluation.

Do not leak ground-truth labels into investigation inputs.

## 21. FastAPI endpoints

Implement documented endpoints for:

- POST /investigations
- GET /investigations/{investigation_id}
- GET /investigations/{investigation_id}/status
- GET /investigations/{investigation_id}/evidence
- GET /investigations/{investigation_id}/trace
- POST /investigations/{investigation_id}/resume
- POST /investigations/{investigation_id}/approve
- POST /investigations/{investigation_id}/reject
- POST /investigations/{investigation_id}/feedback
- POST /documents/ingest
- GET /documents/{document_id}
- POST /retrieval/search
- GET /health
- GET /ready
- GET /metrics

Implement:

- Request and response validation.
- Authentication.
- Authorization.
- Appropriate HTTP status codes.
- Exception handling.
- Pagination.
- Request IDs.
- Idempotency support.
- API documentation.
- Asynchronous investigation execution.

Do not expose administrative ingestion, traces, or evaluation endpoints to unauthorized users.

## 22. Operational dashboard

Build a Streamlit dashboard containing:

### Investigation interface

- Claim ID input.
- Investigation initiation.
- Current investigation status.
- Investigation findings.
- Root cause.
- Recommended actions.
- Supporting evidence.
- Expandable citations.
- Missing information.

### Human review interface

- Pending investigations.
- Approval and rejection.
- Reviewer comments.
- Additional investigation requests.

### Retrieval debugging interface

- Original query.
- Rewritten query.
- Metadata filters.
- Retrieved documents.
- Retrieval scores.
- Reranking results.
- Selected context.

### Evaluation dashboard

- Retrieval metrics.
- Agent evaluation metrics.
- Failure categories.
- Model comparison.
- Chunking comparison.
- Latency.
- Cost.
- Task success rate.

### Observability dashboard

- Execution steps.
- Tool calls.
- Retry attempts.
- Skill selections.
- State transitions.
- Checkpoint information.

Clearly distinguish measured metrics from illustrative or mock values.

## 23. Testing requirements

Implement:

- Unit tests.
- Integration tests.
- End-to-end tests.
- API contract tests.
- Tool contract tests.
- Skill validation tests.
- Retrieval tests.
- Embedding compatibility tests.
- Metadata filtering tests.
- Citation validation tests.
- Checkpoint recovery tests.
- Human approval tests.
- Concurrency tests.
- Security tests.
- Prompt injection tests.
- Regression tests.
- Performance smoke tests.

Use mocked model responses for deterministic automated tests.

Provide separate opt-in integration tests using real model providers.

Test failure scenarios including:

- Model timeout.
- Invalid model output.
- Embedding provider failure.
- Database connection failure.
- Empty retrieval results.
- Conflicting payer policies.
- Missing claim records.
- Invalid tool arguments.
- Unauthorized tool calls.
- Interrupted execution.
- Duplicate requests.
- Corrupted documents.
- OCR failure.
- Malicious document instructions.

## 24. CI/CD and deployment

Implement a GitHub Actions pipeline that runs:

- Formatting checks.
- Linting.
- Type checking.
- Unit tests.
- Integration tests.
- Skill validation.
- Security scanning.
- Dependency scanning.
- Evaluation smoke tests.
- Docker image builds.

Implement configurable regression thresholds for critical evaluation metrics.

Do not allow releases when critical security tests fail.

Provide:

- Dockerfiles.
- Docker Compose configuration.
- Environment variable templates.
- Database migrations.
- Seed scripts.
- Health checks.
- Startup scripts.
- Backup and recovery instructions.
- Deployment documentation.
- Rollback procedures.

Use pinned or locked dependencies.

Provide an optional cloud deployment architecture using AWS or Azure without automatically provisioning paid infrastructure.

## 25. Project repository structure

Use a modular monorepo organized approximately as follows:

```text
healthcare-denial-agent/
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── ARCHITECTURE.md
├── SECURITY.md
├── DEVELOPMENT.md
├── EVALUATION.md
├── DATA_DICTIONARY.md
├── RUNBOOK.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── Makefile
├── docker-compose.yml
├── docs/
│   ├── architecture/
│   ├── adr/
│   └── diagrams/
├── config/
│   ├── models.yaml
│   ├── retrieval.yaml
│   ├── skills.yaml
│   ├── security.yaml
│   └── evaluation.yaml
├── src/
│   ├── api/
│   ├── agents/
│   ├── harness/
│   ├── orchestration/
│   ├── context/
│   ├── models/
│   ├── memory/
│   ├── tools/
│   ├── mcp_servers/
│   ├── rag/
│   │   ├── ingestion/
│   │   ├── parsing/
│   │   ├── ocr/
│   │   ├── chunking/
│   │   ├── embeddings/
│   │   ├── indexing/
│   │   ├── query_processing/
│   │   ├── retrieval/
│   │   ├── reranking/
│   │   ├── context_builder/
│   │   ├── generation/
│   │   ├── citations/
│   │   └── caching/
│   ├── guardrails/
│   ├── security/
│   ├── schemas/
│   ├── persistence/
│   ├── business_rules/
│   └── observability/
├── skills/
├── data/
│   ├── synthetic/
│   ├── policies/
│   └── generators/
├── evals/
│   ├── datasets/
│   ├── retrieval/
│   ├── generation/
│   ├── agents/
│   ├── security/
│   └── reports/
├── experiments/
├── frontend/
├── migrations/
├── scripts/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── security/
└── .github/
    └── workflows/
```

Adjust the structure when justified, but preserve clear separation of responsibilities.

## 26. Implementation phases

Do not attempt to generate the entire system in a single unverified implementation.

Implement incrementally.

### Phase 0: Architecture and planning

- Inspect the existing repository.
- Inspect the available development environment.
- Identify dependency compatibility.
- Create architecture diagrams.
- Create Architecture Decision Records.
- Create an implementation plan.
- Define acceptance criteria.
- Create a threat model.
- Establish evaluation datasets and baseline metrics.

### Phase 1: Foundation

- Repository structure.
- Configuration.
- Database models.
- Database migrations.
- Synthetic data.
- FastAPI foundation.
- Docker Compose.
- Basic tests.

### Phase 2: RAG baseline

- Document ingestion.
- Parsing.
- Chunking.
- Embeddings.
- Vector indexing.
- Dense retrieval.
- Grounded generation.
- Citations.
- Baseline evaluation.

### Phase 3: Advanced RAG

- OCR.
- Layout-aware parsing.
- Hybrid retrieval.
- Metadata filtering.
- Query rewriting.
- Parent-child retrieval.
- Reranking.
- Context construction.
- Retrieval experiments.

### Phase 4: Skill-based architecture

- Skill registry.
- SKILL.md files.
- Progressive disclosure.
- Tool registry.
- Skill selection.
- Skill execution.
- Skill evaluation.

### Phase 5: Agent harness and orchestration

- LangGraph workflow.
- Typed state.
- Controlled execution loop.
- Context manager.
- Agentic retrieval.
- Structured outputs.
- Validation.
- Execution budgets.

### Phase 6: Durable execution and interoperability

- Persistent checkpoints.
- Resume mechanisms.
- Idempotency.
- Human interrupts.
- MCP integration.
- Persistent memory.
- Recovery tests.

### Phase 7: Security and evaluation

- Authentication.
- Authorization.
- Tenant isolation.
- Prompt injection defenses.
- Agent evaluation.
- Security evaluation.
- Regression testing.
- Failure injection.

### Phase 8: Observability and deployment

- Tracing.
- Metrics.
- Operational dashboard.
- Evaluation dashboard.
- CI/CD.
- Containerized deployment.
- Operational documentation.

### Phase 9: Final verification

- Run all automated tests.
- Execute end-to-end investigations.
- Execute retrieval benchmarks.
- Execute agent evaluations.
- Execute security tests.
- Verify restart recovery.
- Verify human approval.
- Verify citation correctness.
- Produce a final engineering report.

## 27. Engineering workflow for the coding agent

Before implementation:

1. Read AGENTS.md and applicable project instructions.
2. Inspect existing files.
3. Review the current implementation plan.
4. Identify the smallest independently testable implementation task.
5. Define acceptance criteria for that task.

During implementation:

- Write actual working code.
- Avoid pseudocode for required functionality.
- Avoid placeholder implementations presented as complete.
- Use clear module boundaries.
- Add type hints.
- Add tests.
- Run relevant tests.
- Fix failures before marking tasks complete.
- Update documentation.
- Record architectural decisions.
- Maintain implementation progress.

Create:

- PLAN.md.
- TASKS.md.
- PROGRESS.md.
- DECISIONS.md.
- KNOWN_ISSUES.md.

Update these files at the end of every implementation phase.

If context compaction or session termination occurs, resume using these files and the current repository state.

Do not modify files outside the project directory.

Do not read unrelated personal files.

Do not commit secrets.

Do not execute destructive commands or provision paid infrastructure without explicit approval.

If parallel coding agents are used, assign non-overlapping ownership and use isolated branches or worktrees.

## 28. Definition of done

The project is complete only when:

- The documented local setup works.
- Docker services start successfully.
- Synthetic data can be generated and loaded.
- Documents can be ingested and indexed.
- Retrieval returns relevant evidence.
- Policy effective dates are respected.
- The investigation agent discovers and loads skills.
- The context manager dynamically assembles context.
- The harness enforces execution boundaries.
- The agent investigates claims end to end.
- Findings include validated citations.
- Insufficient evidence triggers escalation.
- Human review works.
- Interrupted investigations can resume.
- Unauthorized access is rejected.
- Evaluation reports contain actual measured results.
- Automated tests pass or remaining failures are explicitly documented.
- Documentation matches implemented functionality.

Provide commands for:

- Local setup.
- Database initialization.
- Synthetic data generation.
- Document ingestion.
- Starting the backend.
- Starting the frontend.
- Running tests.
- Running RAG evaluations.
- Running agent evaluations.
- Running security evaluations.
- Generating evaluation reports.

## 29. Final deliverables

Deliver:

1. Complete source code.
2. Working local development environment.
3. Synthetic healthcare dataset.
4. Synthetic policy documents.
5. Reusable Agent Skills.
6. Complete RAG pipeline.
7. Controlled agent harness.
8. LangGraph orchestration.
9. MCP servers.
10. Persistent investigation state.
11. Human review workflow.
12. Operational dashboard.
13. Evaluation datasets.
14. Evaluation framework.
15. Measured benchmark reports.
16. Security test suite.
17. Automated tests.
18. CI/CD configuration.
19. Architecture diagrams.
20. Deployment documentation.
21. Engineering decision records.
22. Known limitations and future improvements.

Do not claim that a feature is implemented unless its implementation exists and has been verified.

Clearly distinguish implemented features, experimental features, optional extensions, and future work.

Begin with Phase 0. Create the architecture, threat model, implementation plan, repository structure, and acceptance criteria. Then proceed through the implementation phases in order, validating each phase before moving to the next.