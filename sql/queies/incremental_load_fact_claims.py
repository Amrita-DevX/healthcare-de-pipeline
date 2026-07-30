import pyodbc
import pandas as pd
import os
from google.cloud import bigquery
from data_quality_checks import run_data_quality_checks

SQL_SERVER_CONN_STR = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=localhost,1433;"
    "DATABASE=HealthcareClaimsDB;"
    "UID=sa;PWD=A1!bCcDe@1999;"
)
BQ_PROJECT = "healthcare-de-pipeline"
BQ_DATASET = "healthcare_claims"
PIPELINE_NAME = "fact_claims_incremental_load"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BQ_KEY_PATH = os.path.join(SCRIPT_DIR, "..", "..", "credentials", "healthcare-de-pipeline-9d8179b163a4.json")

sql_conn = pyodbc.connect(SQL_SERVER_CONN_STR)

# Get watermark
watermark_df = pd.read_sql(
    f"SELECT last_successful_run_timestamp FROM etl_watermark_control WHERE pipeline_name = '{PIPELINE_NAME}'",
    sql_conn
)
last_watermark = watermark_df['last_successful_run_timestamp'].iloc[0]
print(f"Last watermark: {last_watermark}")

# Pull changed/new rows
incremental_query = """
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
WHERE last_modified_date > ?
"""

new_rows_df = pd.read_sql(
    incremental_query,
    sql_conn,
    params=[last_watermark.to_pydatetime()]
)
row_count = len(new_rows_df)
print(f"Rows to load: {row_count}")

if row_count > 0:
    # --- Data quality gate: run BEFORE any BigQuery load ---
    valid_providers_df = pd.read_sql("SELECT provider_id FROM dim_provider", sql_conn)
    valid_provider_ids = set(valid_providers_df['provider_id'])

    dq_passed = run_data_quality_checks(new_rows_df, valid_provider_ids, sql_conn, PIPELINE_NAME)

    if not dq_passed:
        print("Data quality checks FAILED. Halting pipeline before BigQuery load.")
        sql_conn.close()
        raise SystemExit("Pipeline halted due to data quality failures. Check data_quality_log for details.")

    print("All data quality checks passed. Proceeding to load.")

    bq_client = bigquery.Client.from_service_account_json(BQ_KEY_PATH)
    staging_table = f"{BQ_PROJECT}.{BQ_DATASET}.fact_claims_incremental_staging"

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
        ]
    )

    date_columns = [
        "claim_date",
        "submitted_date",
        "processed_date",
        "last_modified_date"
    ]
    # Convert claim_amount to float (fixes pyarrow NUMERIC conversion error)
    new_rows_df["claim_amount"] = new_rows_df["claim_amount"].astype(float)

        # Convert DATE columns
    for col in ["claim_date", "submitted_date", "processed_date"]:
        new_rows_df[col] = pd.to_datetime(new_rows_df[col]).dt.date

    # Convert TIMESTAMP column
    new_rows_df["last_modified_date"] = pd.to_datetime(
        new_rows_df["last_modified_date"]
    )

    # Load into BigQuery
    job = bq_client.load_table_from_dataframe(
        new_rows_df,
        staging_table,
        job_config=job_config
    )

    job.result()
    print(f"Loaded {row_count} rows into staging.")

else:
    print("No new data.")

sql_conn.close()