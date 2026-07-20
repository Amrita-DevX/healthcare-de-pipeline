# Synthetic Healthcare Claims Dataset

Generated for portfolio project use — mimics a FACETS-style claims environment.

## Files
| File | Rows | Grain |
|---|---|---|
| `fact_claims.csv` | 5,015 | one row per claim submission |
| `dim_provider.csv` | 50 | one row per provider |
| `dim_member.csv` | 300 | one row per member |
| `dim_diagnosis.csv` | 10 | one row per diagnosis code (ICD-10 style) |

## fact_claims.csv columns
- `claim_id` — unique claim identifier (note: 15 intentional duplicates seeded)
- `member_id` — FK to dim_member (note: ~2% intentionally blank)
- `provider_id` — FK to dim_provider
- `diagnosis_code` — FK to dim_diagnosis
- `claim_date` — date service was rendered
- `submitted_date` — date claim was submitted
- `processed_date` — date claim was finalized (blank if status = PENDING)
- `claim_amount` — dollar amount (note: ~2% intentionally negative)
- `status` — PAID / DENIED / PENDING / IN_REVIEW
- `last_modified_date` — used as the watermark column for incremental loads (Week 3)

## Known seeded data quality issues (by design)
These exist on purpose so your Week 3 data-quality gate has real things to catch:
1. ~2% of rows have a blank `member_id`
2. ~2% of rows have a negative `claim_amount`
3. 15 duplicate `claim_id` rows

Do not clean these before Week 3 — they're your test cases.
