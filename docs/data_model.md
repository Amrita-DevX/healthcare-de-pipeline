# Data Model — Healthcare Claims Pipeline

## Grain

**fact_claims:** One row represents one healthcare claim submission. Each record stores measurable business facts such as claim amount, paid amount, denied amount, processing time, and foreign keys to related dimensions.

---

## Dimensions and SCD Strategy

### dim_provider — SCD Type 2

Provider information can change over time, such as specialty, network status, or practice location. Keeping historical versions allows reports to reflect the provider details that were valid when a claim was processed instead of overwriting past information. This preserves historical accuracy for audits and trend analysis.

### dim_member — SCD Type 1

The pipeline stores the most recent member information because historical changes to demographic attributes such as phone number or email are not required for the analytical use cases in this project. Updating the existing record keeps the dimension simple while supporting operational reporting.

### dim_diagnosis — SCD Type 1

Diagnosis codes (ICD codes) are treated as reference data. When descriptions or classifications are updated, the latest definition replaces the previous one since historical versions are not required for the analytics performed in this pipeline.

### dim_date

A static calendar dimension containing attributes such as day, month, quarter, year, weekday, and fiscal period. This enables efficient time-based analysis without repeatedly calculating date components during queries.

---

# Why Star Schema (Not Snowflake)

A star schema was chosen because it provides a simple and efficient structure for analytical workloads. The fact table joins directly with each dimension, reducing the number of joins required for reporting queries.

Compared to a snowflake schema, the star schema offers:

- Simpler SQL queries that are easier to write and maintain.
- Better query performance for dashboards and BI tools due to fewer joins.
- Easier understanding for business users and analysts.
- Faster aggregation of healthcare claim metrics such as total claims, paid amount, denial rate, and provider performance.

Since this pipeline is designed for analytics rather than transaction processing, prioritizing query performance and ease of reporting makes the star schema the preferred choice.