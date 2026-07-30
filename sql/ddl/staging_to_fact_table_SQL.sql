WITH Deduped AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY claim_id
               ORDER BY last_modified_date DESC
           ) AS rn
    FROM fact_claims_staging
)
INSERT INTO fact_claims (
    claim_id,
    member_id,
    provider_id,
    diagnosis_code,
    claim_date,
    submitted_date,
    processed_date,
    claim_amount,
    status,
    last_modified_date
)
SELECT
    claim_id,
    member_id,
    provider_id,
    diagnosis_code,
    claim_date,
    submitted_date,
    processed_date,
    claim_amount,
    status,
    last_modified_date
FROM Deduped
WHERE rn = 1;