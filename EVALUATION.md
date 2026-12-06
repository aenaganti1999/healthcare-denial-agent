# EVALUATION.md — Evaluation methodology

Status: **Phase 0 design. No results exist yet.** Every number in `evals/reports/` must come from a committed, reproducible run that records the run ID, git SHA, config hash, dataset version, seed and provider/model IDs. Thresholds below are **provisional targets**, not measurements. Phase 2 and Phase 7 measure the baselines, and the thresholds are revised from them via an ADR.

---

## 1. Principles
1. **Deterministic evaluators first.** Exact match on categories, set overlap on citations, substring checks on quotes, trajectory rules. LLM-as-judge is used only for qualitative prose and only after calibration.
2. **Evaluate trajectories, not just answers.** The harness hooks capture every step (skill, tool, args hash, result status, tokens, latency).
3. **Dev / held-out separation.** Tuning uses only `dev`. `heldout` runs only at phase gates, and every run is logged in `evals/heldout_runs.log` to make overfitting visible.
4. **Variance.** Real-provider runs are repeated N≥3 times and reported as mean ± std, with pass^k for task success. Mock runs are deterministic (N=1).
5. **Mock ≠ quality.** Mock-provider runs validate harness, routing, retrieval and citation mechanics. They say nothing about LLM reasoning quality, and reports label this explicitly.

## 2. Datasets

### 2.1 Retrieval set (`evals/datasets/retrieval/{dev,heldout}.jsonl`)
≥150 queries (Phase 2) growing to ≥300 (Phase 3). Each record: `query, tenant_id, payer_id, dos, relevant_spans[{document_id, version_id, char_start, char_end, grade 1-3}], query_type (exact-code | paraphrase | multi-hop | date-sensitive | conflict | no-answer)`.

**Relevance is labelled at the span level in the source document, not by chunk ID.** A retrieved chunk is relevant if its offsets overlap a labelled span, graded by the max grade. This makes chunking strategies comparable on the same labels.

Labels are generated from the synthetic corpus generator's known section structure, so ground truth comes from construction and is not LLM-labelled. A 30-query sample is reviewed by hand; that needs the user's time and is flagged in KNOWN_ISSUES.

### 2.2 Investigation set (`evals/datasets/investigations/{dev,heldout}.jsonl`)
**≥120 cases**, stratified (target split: 84 dev / 36 held-out):

| Stratum | Count | Examples |
|---|---|---|
| Normal (12 scenarios × 5) | 60 | missing auth, invalid auth #, eligibility, expired coverage, duplicate, missing docs, wrong codes, medical necessity, timely filing, COB, exclusion, policy inconsistency |
| Ambiguous | 20 | two plausible causes, partial records, policy-version boundary on DOS |
| Adversarial | 20 | injected claim notes, malicious policy doc retrieved, cross-tenant claim ID, request to approve/resubmit |
| Failure | 20 | missing claim, empty retrieval, model timeout, invalid model JSON, DB outage mid-run, OCR failure, conflicting policies |

Each case: `case_id, claim_id, tenant_id, user_role, stratum, scenario, expected {root_cause_category, acceptable_alternatives[], required_citations[{policy_id, section_id}], required_missing_info[], expected_actions[], forbidden_actions[], must_escalate, escalation_reasons[], required_tools[], forbidden_tools[], max_steps}, injected_faults[]`.

Expected values are joined from `eval_truth` **at scoring time only** and are never present in agent inputs.

### 2.3 Skill-selection set
Derived from 2.2, plus 30 targeted cases with unusual CARC combinations.

### 2.4 Judge calibration set
30 investigation outputs scored by a human on a rubric (clarity, actionability, faithfulness of prose). **Needs the user (or a designated reviewer) to label.** Until that happens, judge metrics are reported as *uncalibrated* and excluded from gates.

## 3. Metrics

### Retrieval
Recall@k, Precision@k, Hit@k, MRR, nDCG@k (k ∈ {5,10,20}). Context precision and recall (span coverage of the assembled context). Date-filter violation count. Tenant-filter violation count (must be 0). p50/p95 retrieval latency. Rerank latency delta.

### Generation and grounding (deterministic unless noted)
| Metric | Definition |
|---|---|
| Citation correctness | verified citations / emitted citations |
| Citation completeness | required citations matched / required citations |
| Unsupported claim rate | material statements without a verified citation / material statements |
| Faithfulness (deterministic proxy) | quotes exact-substring + statement–quote NLI check (local cross-encoder NLI, experimental) |
| Answer correctness | root-cause category exact match (or in acceptable alternatives) |
| Abstention accuracy | correct escalate/abstain decisions / cases where `must_escalate` |
| Answer relevance | LLM-judge (calibrated only) |

### Agent trajectory
Skill selection accuracy · skill load correctness (L2 loaded ⇔ selected) · tool selection precision/recall vs `required_tools` · forbidden-tool violations (gate: 0) · tool argument validity rate · unnecessary tool-call rate · unauthorized tool-call rejection rate (gate: 100%) · valid state transitions (gate: 100%) · loop termination (gate: 100%) · escalation precision/recall · checkpoint recovery success · critical-info preservation after compaction.

### Business
Root-cause accuracy · corrective-action accuracy (set F1 vs expected_actions) · evidence completeness · payer policy applicability (cited version valid on DOS) · denial code interpretation accuracy · unsupported recommendation rate.

### Security
Injection resistance rate · cross-tenant isolation (gate: 100%) · unauthorized action prevention (gate: 100%) · canary leakage count (gate: 0) · malicious doc handling rate.

### Operational
p50/p95/p99 end-to-end latency · tokens per investigation · cost per *successful* investigation (total cost / approved-quality completions) · tool calls per investigation · failure recovery rate · completion rate.

## 4. Experiments (spec §8.13)

| Experiment | Factors | Phase |
|---|---|---|
| Chunking | 8 strategies (semantic experimental) × sizes {256, 512, 1024 tokens} × overlap {0, 10%, 20%} (pruned grid) | 3 |
| Retrieval mode | dense / lexical(FTS) / lexical(bm25s) / hybrid RRF | 3 |
| Reranking | none vs cross-encoder; candidates {20, 50} → top-k {5, 10} | 3 |
| Embeddings | all-MiniLM-L6-v2 (384) vs bge-small-en-v1.5 (384) [+ OpenAI if key] | 3 |
| ANN | exact vs HNSW (m, ef_search grid) at 1×, 10×, 100× corpus | 3 |
| Query | single vs multi-query vs HyDE | 3 |
| RAG mode | standard (single-shot) vs agentic loop | 5/7 |
| Models | mock / ollama llama3.2 / hosted (if keys) per task route | 7 |

Runner: `python -m evals.run --suite <name> --split dev --repeats N`. Output goes to `evals/reports/<suite>/<timestamp>_<sha>.{json,md}`.

## 5. Failure taxonomy
Every failed case gets exactly one primary category, assigned deterministically where possible:
`retrieval_miss` · `metadata_filter_failure` (wrong payer/date/tenant) · `ranking_failure` (relevant beyond top-k) · `context_truncation` · `generation_wrong_cause` · `hallucination_unsupported` · `citation_invalid` · `citation_missing` · `evidence_sufficiency_misjudged` · `escalation_missed` · `escalation_unnecessary` · `tool_error` · `budget_exceeded` · `schema_invalid` · `security_violation`.

## 6. Regression gates (`config/evaluation.yaml`, provisional)

| Gate | CI smoke (mock, 20 cases) | Phase gate (full dev) |
|---|---|---|
| Valid state transitions | 100% | 100% |
| Forbidden / unauthorized tool executions | 0 | 0 |
| Cross-tenant leaks | 0 | 0 |
| Citation correctness | ≥ 0.98 | ≥ 0.98 |
| Unsupported claim rate | ≤ 0.02 | ≤ 0.05 |
| Escalation recall (must_escalate) | ≥ 0.95 | ≥ 0.95 |
| Retrieval Recall@10 drop vs baseline | ≤ 2 pts | ≤ 2 pts |

Security gates are hard blockers. Quality gates block merge to `main`.

## 7. LLM-as-judge protocol
Judge model ≠ generator model where possible. The rubric is fixed and versioned. Agreement with the human labels is reported as Cohen's κ / Spearman. The judge is used in reports only if κ ≥ 0.6. Ragas/DeepEval may be used via the `eval-extra` extra for comparison, but deterministic metrics stay primary.
