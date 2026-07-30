import pandas as pd

def check_null_member_ids(df):
    failed = df[df['member_id'].isna() | (df['member_id'] == '')]
    return len(failed), failed

def check_negative_claim_amounts(df):
    failed = df[df['claim_amount'] < 0]
    return len(failed), failed

def check_duplicate_claim_ids(df):
    dup_counts = df['claim_id'].value_counts()
    dup_ids = dup_counts[dup_counts > 1].index.tolist()
    failed = df[df['claim_id'].isin(dup_ids)]
    return len(failed), failed

def check_orphaned_provider_ids(df, valid_provider_ids):
    failed = df[~df['provider_id'].isin(valid_provider_ids)]
    return len(failed), failed

def run_data_quality_checks(df, valid_provider_ids, sql_conn, pipeline_name):
    checks = {
        "null_member_ids": check_null_member_ids(df),
        "negative_claim_amounts": check_negative_claim_amounts(df),
        "duplicate_claim_ids": check_duplicate_claim_ids(df),
        "orphaned_provider_ids": check_orphaned_provider_ids(df, valid_provider_ids),
    }
    overall_pass = True
    cursor = sql_conn.cursor()
    for check_name, (failed_count, failed_rows) in checks.items():
        status = "PASS" if failed_count == 0 else "FAIL"
        if status == "FAIL":
            overall_pass = False
        cursor.execute("""
            INSERT INTO data_quality_log (pipeline_name, check_name, check_status, failed_row_count, check_details)
            VALUES (?, ?, ?, ?, ?)
        """, (pipeline_name, check_name, status, failed_count,
              f"Sample failed claim_ids: {failed_rows['claim_id'].head(3).tolist()}" if failed_count > 0 else ""))
        print(f"{check_name}: {status} ({failed_count} rows failed)")
    sql_conn.commit()
    return overall_pass