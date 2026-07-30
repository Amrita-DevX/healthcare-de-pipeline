
"""
ONE-TIME / AD-HOC SCRIPT
Purpose: Fully reload fact_claims from SQL Server (source of truth) into a
BigQuery staging table, to fix an earlier incomplete load (only 357 of ~4,985
rows had made it into BigQuery's fact_claims via the original UI upload).
 
This is intentionally kept separate from incremental_load_fact_claims.py
so the watermark-based incremental logic is never touched by this one-off fix.
 
After running this script:
  1. Verify row count in fact_claims_full_reload_staging matches SQL Server count.
  2. Run the CTAS dedup/upsert query against this staging table to rebuild
     fact_claims correctly (partitioned + clustered).
  3. Reset the watermark in etl_watermark_control to a timestamp AFTER this
     reload, so the next incremental run doesn't try to reprocess everything.
"""
 
import os
import pyodbc
import pandas as pd
from google.cloud import bigquery
 
# --- Config ---
SQL_SERVER_CONN_STR = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=localhost,1433;"
    "DATABASE=HealthcareClaimsDB;"
    "UID=sa;PWD=A1!bCcDe@1999;"
)
BQ_PROJECT = "healthcare-de-pipeline"
BQ_DATASET = "healthcare_claims"
STAGING_TABLE = f"{BQ_PROJECT}.{BQ_DATASET}.fact_claims_full_reload_staging"
 
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BQ_KEY_PATH = os.path.join(
    SCRIPT_DIR, "..", "..", "credentials", "healthcare-de-pipeline-9d8179b163a4.json"
)
 
# --- Step 1: Pull ALL rows from SQL Server fact_claims (source of truth) ---
sql_conn = pyodbc.connect(SQL_SERVER_CONN_STR)
 
full_query = """
SELECT claim_id,
       member_id,
       provider_id,
       diagnosis_code,
       claim_date,
       submitted_date,
       processed_date,
       claim_amount,
       status,
       last_modified_date
FROM fact_claims
"""
 
all_rows_df = pd.read_sql(full_query, sql_conn)
sql_conn.close()
 
row_count = len(all_rows_df)
print(f"Total rows pulled from SQL Server fact_claims: {row_count}")
 
if row_count == 0:
    raise SystemExit("No rows returned from SQL Server — aborting before touching BigQuery.")
 
# --- Step 2: Type conversions (same fixes as incremental script) ---
# claim_amount: SQL Server DECIMAL -> pandas Decimal -> cast to float
# (BigQuery side will be FLOAT here; CTAS step later casts back to NUMERIC
#  in the real fact_claims table, same pattern as the incremental load)
all_rows_df["claim_amount"] = all_rows_df["claim_amount"].astype(float)
 
for col in ["claim_date", "submitted_date", "processed_date"]:
    all_rows_df[col] = pd.to_datetime(all_rows_df[col]).dt.date
 
all_rows_df["last_modified_date"] = pd.to_datetime(all_rows_df["last_modified_date"])
 
# --- Step 3: Load into a dedicated staging table (WRITE_TRUNCATE = full overwrite) ---
bq_client = bigquery.Client.from_service_account_json(BQ_KEY_PATH)
 
job_config = bigquery.LoadJobConfig(
    write_disposition="WRITE_TRUNCATE",
    schema=[
        bigquery.SchemaField("claim_id", "STRING"),
        bigquery.SchemaField("member_id", "STRING"),
        bigquery.SchemaField("provider_id", "STRING"),
        bigquery.SchemaField("diagnosis_code", "STRING"),
        bigquery.SchemaField("claim_date", "DATE"),
        bigquery.SchemaField("submitted_date", "DATE"),
        bigquery.SchemaField("processed_date", "DATE"),
        bigquery.SchemaField("claim_amount", "FLOAT64"),
        bigquery.SchemaField("status", "STRING"),
        bigquery.SchemaField("last_modified_date", "TIMESTAMP"),
    ],
)
 
job = bq_client.load_table_from_dataframe(all_rows_df, STAGING_TABLE, job_config=job_config)
job.result()
 
print(f"Loaded {row_count} rows into {STAGING_TABLE}")
print("Next steps:")
print("  1. Verify row count in BigQuery matches SQL Server count above.")
print("  2. Run the CTAS query to rebuild fact_claims from this staging table.")
print("  3. Update etl_watermark_control with a fresh timestamp (now, in UTC).")
 
