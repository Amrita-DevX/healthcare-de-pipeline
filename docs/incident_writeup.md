# Incident Report — Healthcare Claims Pipeline

**Pipeline:** `fact_claims_incremental_load`
**Environment:** Local dev (SQL Server via Docker + BigQuery sandbox)
**Date range:** 2026-07-29 to 2026-08-01

---

## Incident 1: Bad batch — data quality failures

**What broke**
A batch of new/updated claims was inserted into the source (`fact_claims` in SQL Server) containing three distinct data quality problems in one run: a null `member_id`, a negative `claim_amount`, and (in a separate test) an orphaned `provider_id` not present in `dim_provider`.

**How I found it**
The pipeline's data quality gate ran four checks against every incoming batch — null member IDs, negative claim amounts, duplicate claim IDs, and orphaned provider references — before any data reached BigQuery. Each check's pass/fail result and failed-row count was logged to `data_quality_log` with a timestamp, giving a full audit trail per run. The orphaned-provider case was actually caught even earlier, at the database level, by a foreign key constraint on `fact_claims.provider_id` — meaning the pipeline has two independent layers of defense for that specific failure mode: SQL Server's referential integrity constraint, and the pipeline's own Python-level check (which matters for any future source that might not enforce the same constraints).

**Impact if undetected**
Had these rows reached BigQuery unfiltered, a null `member_id` would break any downstream join to member data for that claim; a negative `claim_amount` would silently distort dollar totals in any aggregate reporting (e.g., total claims paid by provider); and an orphaned `provider_id` would create a fact row with no valid dimension match, corrupting provider-level rollups.

**Fix**
Initial version: the pipeline halted entirely on any failed check (`SystemExit`), preventing any data — good or bad — from loading until the batch was clean. This worked, but testing revealed a real limitation (see "what I'd add," below), which led to a redesign.

**Final design — quarantine instead of full halt**
Rather than blocking the entire run over one bad row, the pipeline now splits each batch: rows that pass all checks proceed to load into BigQuery normally; rows that fail any check are written to a dedicated `fact_claims_quarantine` table with a `rejection_reason` (e.g., `NULL_MEMBER_ID;NEGATIVE_CLAIM_AMOUNT` if a row fails more than one check) and a workflow status (`OPEN`). The overall pipeline run still succeeds — it just processes what it safely can.

**What I'd add to prevent recurrence / what I actually added after testing**
- *Initial gap found:* a full-halt design means a single permanently-bad row (e.g., a source record nobody fixes) blocks every future run indefinitely. I found this by reasoning through what would happen on the next incremental run if a bad row were never corrected — it would keep re-triggering the halt forever.
- *Fix implemented:* redesigned to a quarantine pattern (above), with an additional recheck mechanism — each run re-checks previously quarantined `claim_id`s directly by ID (independent of the watermark), so a row that's fixed at the source is automatically picked up and marked `RESOLVED` on the next run, without needing a person to manually intervene in the pipeline itself.
- *Ownership note:* a DE's role here is to detect and quarantine, not to unilaterally "fix" source data — correcting a claim's actual member_id or amount is a decision that belongs to whoever owns the source system, since the DE doesn't own the business meaning of the data. In a real environment, quarantined rows would generate an alert or ticket to that team.

---

## Incident 2: Schema change — column rename

**What broke**
The source table's `provider_id` column was renamed to `provider_ref_id` without any change to the pipeline code — simulating a common real-world scenario where an upstream system changes its schema without notifying downstream consumers.

**How I found it**
Unlike Incident 1, this wasn't caught by any data quality check — it was caught by the pipeline crashing outright, with a clear SQL Server error: `Invalid column name 'provider_id'`. The pipeline's extraction query explicitly selects `provider_id` by name, so the moment that column no longer existed under that name, the query failed at execution.

**Why this is a different, more dangerous failure class than Incident 1**
My data quality checks validate *row-level data values* — they have no visibility into *schema structure*. This incident only surfaced because the specific column I query by name happened to be the one that changed, causing an immediate, loud failure. If a column my query doesn't reference had been renamed, or a new column had been silently added, the pipeline might have continued running with no error at all — a much more dangerous, silent failure mode than a crash, because nothing would visibly indicate anything was wrong.

**Fix**
In this test environment, I reverted the rename locally to restore the original column name. In a real production scenario, reverting a source system's schema is not something a downstream DE typically has the authority to do — that table usually belongs to a different team, and unilaterally changing it back could break other consumers depending on it. The realistic fix is the opposite: **update the pipeline to adapt to the new schema**, e.g., changing the extraction query to `SELECT ... provider_ref_id AS provider_id ...` so the rest of the pipeline logic (which expects `provider_id`) continues to work unchanged.

**What I'd add to prevent recurrence**
- A lightweight schema validation check at the very start of the pipeline run — comparing the source table's actual column names/types against an expected schema definition, and failing fast with a clear, specific message ("expected column provider_id not found") before attempting the full extraction query. This would surface the same problem faster and more explicitly than waiting for a raw SQL error partway through the run.
- Schema-drift alerting should be treated as a distinct alert category from data-quality alerting — they have different causes (upstream contract change vs. bad individual records) and likely warrant different urgency and different response owners.
- Any intentional schema change to a pipeline's own owned artifacts should go through the same branch → PR → review process as regular code changes, ideally with a data governance or cross-team sign-off specifically for schema changes, since they can silently break downstream consumers who aren't part of the review.

---

## General lessons from both incidents

- A pipeline that fails completely on any single bad row (Incident 1's original design) is a naive first version — real systems need to process what's safely correct while isolating what isn't, so one bad record doesn't block everything else indefinitely.
- Not all failures are the same category: **data quality failures** (bad values, still structurally valid) and **schema failures** (structural contract breaks) need different detection mechanisms and different response paths — a pipeline that only guards against one is only half protected.
- A pipeline's own internal state (like a watermark) needs to be handled carefully and automatically, not left as a manual step — I found this directly when a forgotten manual watermark update caused the pipeline to silently reprocess a much larger backlog than intended on a later run.
