import pyodbc
import pandas as pd
import os
from google.cloud import bigquery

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

# --- Get watermark ---
watermark_df = pd.read_sql(
    f"SELECT last_successful_run_timestamp FROM etl_watermark_control WHERE pipeline_name = '{PIPELINE_NAME}'",
    sql_conn
)
last_watermark = watermark_df['last_successful_run_timestamp'].iloc[0]
print(f"Last watermark: {last_watermark}")

# --- Capture extraction start time from the DB server itself (before the query runs) ---
# Using the DB server's own clock (not the client machine's) avoids clock-skew issues.
# Capturing it BEFORE the query runs — rather than after load completes, or by taking
# max(last_modified_date) from the pulled rows — avoids two separate problems:
#   1. Silently skipping a row that gets modified in the source WHILE this run is
#      still processing (would happen if we used GETDATE() at completion instead).
#   2. Datetime precision mismatches between what's pulled and what's stored back,
#      which can make an already-loaded row's own timestamp compare as "greater than"
#      itself on the next run and get reprocessed unnecessarily.
ts_df = pd.read_sql("SELECT GETDATE() AS ts", sql_conn)
extraction_start_time = ts_df['ts'].iloc[0]

# --- Pull changed/new rows (normal incremental pull, watermark-based) ---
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

incremental_rows_df = pd.read_sql(
    incremental_query,
    sql_conn,
    params=[last_watermark.to_pydatetime()]
)
print(f"Rows pulled via incremental watermark filter: {len(incremental_rows_df)}")

# --- Recheck open quarantine rows independently of the watermark ---
# These are re-fetched by claim_id, not by timestamp, so a fix at the source
# is always picked up on the next run regardless of where its timestamp falls.
open_quarantine_ids_df = pd.read_sql(
    "SELECT claim_id FROM fact_claims_quarantine WHERE quarantine_status = 'OPEN'",
    sql_conn
)
open_quarantine_ids = open_quarantine_ids_df['claim_id'].tolist()

if open_quarantine_ids:
    placeholders = ",".join(["?"] * len(open_quarantine_ids))
    recheck_query = f"""
        SELECT claim_id, member_id, provider_id, diagnosis_code,
               claim_date, submitted_date, processed_date,
               claim_amount, status, last_modified_date
        FROM fact_claims
        WHERE claim_id IN ({placeholders})
    """
    recheck_rows_df = pd.read_sql(recheck_query, sql_conn, params=open_quarantine_ids)
    print(f"Rechecked {len(recheck_rows_df)} open quarantine claim(s) from source.")
else:
    recheck_rows_df = pd.DataFrame(columns=incremental_rows_df.columns)
    print("No open quarantine rows to recheck.")

# --- Combine: incremental pull + quarantine recheck, dedup by claim_id (keep freshest source row) ---
new_rows_df = pd.concat([incremental_rows_df, recheck_rows_df], ignore_index=True)
new_rows_df = new_rows_df.drop_duplicates(subset="claim_id", keep="last")
row_count = len(new_rows_df)
print(f"Total rows to evaluate this run (incremental + recheck, deduped): {row_count}")

if row_count == 0:
    print("No new data.")
    sql_conn.close()
else:
    # --- Data quality checks: identify bad rows without halting the whole run ---
    valid_providers_df = pd.read_sql("SELECT provider_id FROM dim_provider", sql_conn)
    valid_provider_ids = set(valid_providers_df['provider_id'])

    null_member_id_mask = new_rows_df['member_id'].isna() | (new_rows_df['member_id'] == '')
    negative_amount_mask = new_rows_df['claim_amount'] < 0
    duplicate_claim_id_mask = new_rows_df['claim_id'].duplicated(keep=False)
    orphaned_provider_mask = ~new_rows_df['provider_id'].isin(valid_provider_ids)

    # Build a reason column so quarantine rows are self-explanatory
    def build_reason(row_idx):
        reasons = []
        if null_member_id_mask[row_idx]:
            reasons.append("NULL_MEMBER_ID")
        if negative_amount_mask[row_idx]:
            reasons.append("NEGATIVE_CLAIM_AMOUNT")
        if duplicate_claim_id_mask[row_idx]:
            reasons.append("DUPLICATE_CLAIM_ID")
        if orphaned_provider_mask[row_idx]:
            reasons.append("ORPHANED_PROVIDER_ID")
        return ";".join(reasons)

    bad_mask = (
        null_member_id_mask |
        negative_amount_mask |
        duplicate_claim_id_mask |
        orphaned_provider_mask
    )

    good_rows_df = new_rows_df[~bad_mask].copy()
    bad_rows_df = new_rows_df[bad_mask].copy()

    if len(bad_rows_df) > 0:
        bad_rows_df['rejection_reason'] = [build_reason(i) for i in bad_rows_df.index]

    print(f"Good rows: {len(good_rows_df)}  |  Quarantined rows: {len(bad_rows_df)}")

    # --- Log a summary of each check to data_quality_log (audit trail) ---
    checks_summary = {
        "null_member_ids": int(null_member_id_mask.sum()),
        "negative_claim_amounts": int(negative_amount_mask.sum()),
        "duplicate_claim_ids": int(duplicate_claim_id_mask.sum()),
        "orphaned_provider_ids": int(orphaned_provider_mask.sum()),
    }

    cursor = sql_conn.cursor()
    for check_name, failed_count in checks_summary.items():
        status = "PASS" if failed_count == 0 else "FAIL"
        cursor.execute("""
            INSERT INTO data_quality_log (pipeline_name, check_name, check_status, failed_row_count, check_details)
            VALUES (?, ?, ?, ?, ?)
        """, (PIPELINE_NAME, check_name, status, failed_count,
              f"{failed_count} row(s) quarantined" if failed_count > 0 else ""))
        print(f"{check_name}: {status} ({failed_count} rows failed)")
    sql_conn.commit()

    # --- Upsert quarantine table: insert new OPEN rows, update existing OPEN rows in place ---
    if len(bad_rows_df) > 0:
        for _, r in bad_rows_df.iterrows():
            existing = cursor.execute(
                "SELECT quarantine_id FROM fact_claims_quarantine WHERE claim_id = ? AND quarantine_status = 'OPEN'",
                (r['claim_id'],)
            ).fetchone()

            if existing:
                cursor.execute("""
                    UPDATE fact_claims_quarantine
                    SET member_id = ?, provider_id = ?, diagnosis_code = ?,
                        claim_date = ?, submitted_date = ?, processed_date = ?,
                        claim_amount = ?, status = ?, last_modified_date = ?,
                        rejection_reason = ?, last_checked_at = GETDATE()
                    WHERE quarantine_id = ?
                """, (
                    r['member_id'], r['provider_id'], r['diagnosis_code'],
                    r['claim_date'], r['submitted_date'], r['processed_date'],
                    float(r['claim_amount']), r['status'], r['last_modified_date'],
                    r['rejection_reason'], existing[0]
                ))
            else:
                cursor.execute("""
                    INSERT INTO fact_claims_quarantine
                    (claim_id, member_id, provider_id, diagnosis_code, claim_date,
                     submitted_date, processed_date, claim_amount, status,
                     last_modified_date, rejection_reason, quarantine_status,
                     first_quarantined_at, last_checked_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', GETDATE(), GETDATE())
                """, (
                    r['claim_id'], r['member_id'], r['provider_id'], r['diagnosis_code'],
                    r['claim_date'], r['submitted_date'], r['processed_date'],
                    float(r['claim_amount']), r['status'], r['last_modified_date'], r['rejection_reason']
                ))
        sql_conn.commit()
        print(f"Upserted {len(bad_rows_df)} row(s) into fact_claims_quarantine (still OPEN).")

    # --- Mark any previously-quarantined claim_ids as RESOLVED if they now pass all checks ---
    now_clean_ids = [cid for cid in good_rows_df['claim_id'] if cid in open_quarantine_ids]
    if now_clean_ids:
        placeholders = ",".join(["?"] * len(now_clean_ids))
        cursor.execute(f"""
            UPDATE fact_claims_quarantine
            SET quarantine_status = 'RESOLVED', resolved_at = GETDATE()
            WHERE claim_id IN ({placeholders}) AND quarantine_status = 'OPEN'
        """, now_clean_ids)
        sql_conn.commit()
        print(f"Marked {len(now_clean_ids)} claim(s) as RESOLVED in quarantine: {now_clean_ids}")

    # --- Proceed to load ONLY the good rows into BigQuery staging ---
    if len(good_rows_df) == 0:
        print("No good rows to load this run. Watermark NOT advanced since nothing was successfully loaded.")
    else:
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

        # Type conversions (good rows only)
        good_rows_df["claim_amount"] = good_rows_df["claim_amount"].astype(float)
        for col in ["claim_date", "submitted_date", "processed_date"]:
            good_rows_df[col] = pd.to_datetime(good_rows_df[col]).dt.date
        good_rows_df["last_modified_date"] = pd.to_datetime(good_rows_df["last_modified_date"])

        job = bq_client.load_table_from_dataframe(good_rows_df, staging_table, job_config=job_config)
        job.result()
        print(f"Loaded {len(good_rows_df)} good row(s) into staging.")
        print("Next: run the CTAS upsert in BigQuery to merge staging into fact_claims.")

        # --- Auto-update watermark using the EXTRACTION START TIME captured earlier ---
        # Advancing to this run's own extraction-start timestamp (rather than a value
        # derived from the pulled rows) is safe now, because retrying bad rows is handled
        # separately by the quarantine recheck step above (by claim_id, independent of the
        # watermark). This also sidesteps the row-data-derived precision mismatch that
        # caused an already-loaded good row to get reprocessed on the very next run.
        new_watermark = extraction_start_time
        update_cursor = sql_conn.cursor()
        update_cursor.execute("""
            UPDATE etl_watermark_control
            SET last_successful_run_timestamp = ?,
                last_run_status = 'SUCCESS',
                last_run_row_count = ?,
                updated_at = GETDATE()
            WHERE pipeline_name = ?
        """, (new_watermark.to_pydatetime(), len(good_rows_df), PIPELINE_NAME))
        sql_conn.commit()
        print(f"Watermark auto-updated to {new_watermark} (based on this run's incremental pull).")

    sql_conn.close()