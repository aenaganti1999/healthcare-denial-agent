# DATA_DICTIONARY.md — Data definitions

Status: **Phase 0 design.** Physical columns will be finalized in Phase 1 migrations and this file will be updated to match them. **All data is synthetic.** No real patients, providers, payers or payer policies.

## 1. Conventions
- PKs: `UUID` (v7, time-ordered) unless noted. Human-facing IDs are separate, unique columns.
- Every tenant-scoped table has `tenant_id UUID NOT NULL` and RLS.
- Timestamps are `timestamptz` (UTC). Business dates (DOS, effective dates) are `date`.
- Money is `numeric(12,2)` in USD.
- `synthetic boolean NOT NULL DEFAULT true` on core entity tables (CI guard).

## 2. Identifier formats

| ID | Format | Example |
|---|---|---|
| Claim | `CLM-` + 10 digits | `CLM-0000012345` |
| Member | `MBR-` + 9 alnum | `MBR-7Q2K9X1LA` |
| Authorization | `AUTH-` + payer prefix + 8 digits | `AUTH-NRH-00412233` |
| Provider NPI (synthetic) | 10 digits, valid Luhn, `9` prefix range reserved for synthetic | `9123456782` |
| Payer | `PYR-` + 3 letters | `PYR-NRH` |
| Policy | `POL-<payer>-<topic>-<nnn>` | `POL-NRH-PA-012` |
| Investigation | UUID v7 | — |

Validation regexes live in `schemas/identifiers.py` and are the single source for API validation, query understanding and SQLi defenses.

## 3. Schema `core` (synthetic healthcare)

| Table | Key columns | Notes |
|---|---|---|
| tenants (`auth`) | id, name | 3 synthetic provider organizations |
| payers | id, payer_code, name, timely_filing_days, requires_auth_for[] | ≥5 fictional payers (e.g., "Northridge Health Plan (SYNTHETIC)") |
| plans | id, payer_id, plan_code, plan_type (HMO/PPO/EPO/Medicare-Adv-like/Medicaid-like), network | |
| patients | id, tenant_id, member_id, first_name, last_name, dob, sex | Faker names; used to test redaction |
| coverages | id, patient_id, plan_id, priority (primary/secondary), effective_date, termination_date, status | drives eligibility, expired coverage, COB |
| providers | id, tenant_id, npi, name, specialty, network_status | |
| claims | id, tenant_id, claim_number, patient_id, provider_id, coverage_id, claim_type (professional/institutional), dos_from, dos_to, submitted_date, received_date, total_billed, total_paid, status (paid/denied/partial/pending), place_of_service, prior_claim_number (resubmission), authorization_number_submitted | |
| claim_lines | id, claim_id, line_no, procedure_code, code_system (HCPCS/CPT), modifiers[], units, billed_amount, paid_amount, line_status | |
| claim_diagnoses | claim_id, seq, icd10_code, is_primary | |
| authorizations | id, tenant_id, auth_number, patient_id, payer_id, procedure_codes[], valid_from, valid_to, units_approved, status (approved/denied/pending/expired) | |
| denials | id, claim_id, claim_line_id NULL, group_code (CO/PR/OA/PI), carc_code, rarc_codes[], denial_date, amount | data the agent may see |
| carc_codes | code, synthetic_description, category | paraphrased (ADR-015) |
| rarc_codes | code, synthetic_description | paraphrased |
| denial_categories | category, description, skills[] | maps codes → skills |
| claim_documents | id, claim_id, doc_type (op_note, med_record, auth_letter, referral, eob, itemized_bill), object_key, received_date | links to the RAG corpus |
| policy_registry | policy_id, payer_id, topic, title | logical policy, versions live in `rag` |

**Denial categories (enum):** `prior_auth_missing, prior_auth_invalid, eligibility, coverage_terminated, duplicate, missing_documentation, coding_error, medical_necessity, timely_filing, coordination_of_benefits, coverage_exclusion, policy_inconsistency, other`.

## 4. Schema `eval_truth` (ground truth, isolated)

| Table | Columns |
|---|---|
| claim_labels | claim_id, scenario, true_root_cause_category, acceptable_alternatives[], is_ambiguous, generator_seed, notes |
| expected_evidence | claim_id, policy_id, section_id, required (bool) |
| expected_actions | claim_id, action_code |
| corpus_spans | query_id, document_id, version_id, char_start, char_end, grade |

No grant to `agent_ro`, `agent_rw` or `app_rw` (ADR-014).

## 5. Schema `rag`

| Table | Key columns |
|---|---|
| documents | id, tenant_id (NULL = shared corpus), source_uri, doc_type (payer_policy, med_necessity_policy, prior_auth_guideline, eligibility_guideline, billing_coding_policy, carc_rarc_reference, appeal_guideline, coverage_exclusion, claim_documentation, historical_investigation), payer_id, policy_id, acl_roles[], created_at, deleted_at |
| document_versions | id, document_id, version_label, content_sha256, effective_date, expiration_date NULL, language, object_key_original, object_key_parsed, parser, parser_version, ingest_status, supersedes_version_id, deleted_at |
| ingestion_jobs | id, source, status (pending/running/succeeded/failed/skipped_duplicate), error_code, error_detail, started_at, finished_at, stats jsonb |
| chunks | id, version_id, parent_chunk_id, strategy, ordinal, text, token_count, page_start, page_end, section_title, heading_path[], char_start, char_end, is_table, risk_flags[], tsv (generated tsvector), denormalized: tenant_id, payer_id, policy_id, doc_type, effective_date, expiration_date, acl_roles[], deleted_at |
| embedding_spaces | id, name, provider, model, revision, dim, normalized, distance, created_at, status |
| chunk_embeddings | chunk_id, space_id, embedding vector (untyped), created_at — PK (chunk_id, space_id) |
| index_versions | id, space_id, version, reason, created_at |

Filter fields are denormalized onto `chunks` so the ACL, tenant and date predicates run in the same index-assisted query as ranking.

## 6. Schema `agent`

| Table | Key columns |
|---|---|
| investigations | id, tenant_id, claim_id, created_by, status, stage, human_review_required, review_reasons[], evidence_version, result jsonb, usage jsonb, config_hash, skill_versions jsonb, model_ids jsonb, version (optimistic lock), timestamps |
| investigation_events | id, investigation_id, seq, ts, type (state_transition, skill_selected, skill_loaded, tool_call, model_call, retrieval, context_assembled, checkpoint, validation_failure, retry, review, terminal), payload jsonb (metadata only) — append-only |
| tool_calls | id, investigation_id, tool, args_hash, args_redacted jsonb, status, error_code, latency_ms, idempotency_key UNIQUE NULL |
| model_calls | id, investigation_id, purpose, provider, model_id, input_tokens, output_tokens, cost_usd, latency_ms, context_manifest jsonb, status |
| review_tasks | id, investigation_id, tenant_id, action_hash, evidence_version, proposed_action jsonb, reasons[], priority, status (open/approved/rejected/info_requested/stale), idempotency_key UNIQUE |
| review_decisions | id, review_task_id, reviewer_id, decision, comment, action_hash, evidence_version, ts — append-only |
| feedback | id, investigation_id, user_id, rating (correct/partially_correct/incorrect), corrected_root_cause, comment |
| memory_items | id, tenant_id, kind (episodic), source_investigation_id, summary, root_cause_category, content_sha256, provenance jsonb, status, expires_at, superseded_by |
| jobs | id, kind, investigation_id, payload, status (queued/running/done/failed/dead_letter), attempts, max_attempts, lease_until, run_after, last_error, idempotency_key UNIQUE |
| idempotency_keys | key, user_id, request_hash, status, response jsonb, created_at, expires_at |

**Investigation status enum:** `queued, running, awaiting_review, escalated, approved, rejected, info_requested, failed, cancelled, dead_letter`.

## 7. Investigation result contract (API)
`investigation_id, claim_id, payer, denial_codes[{group, carc, rarc[]}], root_cause{category, statement, status, citations[]}, alternative_causes[], supporting_evidence[], policy_citations[{document_id, version_id, policy_id, page, section_path, quote}], missing_information[], recommended_actions[{action, rationale, risk_tier}], evidence_sufficiency (sufficient|partial|insufficient), human_review_required, review_reasons[], status, execution{started_at, finished_at, steps, tool_calls, tokens, cost_usd, models[], skills[{name, version}], config_hash}`.

## 8. Code systems and licensing (ADR-015)

| System | Use | Source / licensing stance |
|---|---|---|
| ICD-10-CM | diagnoses | public domain (CDC/CMS). Real codes, small curated subset |
| HCPCS Level II | supplies, drugs, some procedures | public domain (CMS) |
| CPT | procedures | **numbers only + synthetic descriptors**, no AMA text |
| CARC / RARC | denial reasons | code numbers + **synthetic paraphrased descriptions**, labelled non-official |
| Payer policies | all | fully fictional payers and requirements, each page watermarked `SYNTHETIC — NOT A REAL PAYER POLICY` |

## 9. Synthetic data generation
- `data/generators/`: deterministic with `--seed`. Scenario injectors produce each denial pattern and write labels **only** to `eval_truth`.
- Volume targets: 10,000+ claims (~35% denied), ~6,000 patients, ~400 providers, 5–6 payers, 3 tenants, ≥120 policy docs with versions and planted conflicts, ≥20 scanned PDFs, claim documentation docs for a subset of claims.
- Deliberate noise: missing values, conflicting records (e.g., auth number typo vs auth table), duplicate submissions, coverage-termination boundaries on DOS.
