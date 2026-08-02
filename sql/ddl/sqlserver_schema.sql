CREATE DATABASE HealthcareClaimsDB;
GO
USE HealthcareClaimsDB;
GO

CREATE TABLE dim_provider (
    provider_id VARCHAR(10) PRIMARY KEY,
    provider_name VARCHAR(100),
    specialty VARCHAR(50),
    city VARCHAR(50),
    npi_number VARCHAR(20),
    effective_date DATE,
    end_date DATE,
    is_current BIT
);

CREATE TABLE dim_member (
    member_id VARCHAR(10) PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    date_of_birth DATE,
    gender VARCHAR(1),
    plan_type VARCHAR(10)
);

CREATE TABLE dim_diagnosis (
    diagnosis_code VARCHAR(10) PRIMARY KEY,
    description VARCHAR(200),
    category VARCHAR(50)
);

CREATE TABLE dim_date (
    date_key DATE PRIMARY KEY,
    year INT,
    month INT,
    day INT,
    quarter INT,
    week INT
);

CREATE TABLE fact_claims (
    claim_id VARCHAR(15) PRIMARY KEY,
    member_id VARCHAR(10) FOREIGN KEY REFERENCES dim_member(member_id),
    provider_id VARCHAR(10) FOREIGN KEY REFERENCES dim_provider(provider_id),
    diagnosis_code VARCHAR(10) FOREIGN KEY REFERENCES dim_diagnosis(diagnosis_code),
    claim_date DATE,
    submitted_date DATE,
    processed_date DATE,
    claim_amount DECIMAL(10,2),
    status VARCHAR(20),
    last_modified_date DATETIME
);

-- Step 1: Staging table, no PK constraint, accepts dirty data as-is
CREATE TABLE fact_claims_staging (
    claim_id VARCHAR(15),
    member_id VARCHAR(10),
    provider_id VARCHAR(10),
    diagnosis_code VARCHAR(10),
    claim_date DATE,
    submitted_date DATE,
    processed_date DATE,
    claim_amount DECIMAL(10,2),
    status VARCHAR(20),
    last_modified_date DATETIME
);

CREATE TABLE etl_watermark_control (
    pipeline_name VARCHAR(100) PRIMARY KEY,
    last_successful_run_timestamp DATETIME,
    last_run_status VARCHAR(20),
    last_run_row_count INT,
    updated_at DATETIME DEFAULT GETDATE()
);


CREATE TABLE data_quality_log (
    log_id INT IDENTITY(1,1) PRIMARY KEY,
    pipeline_name VARCHAR(100),
    check_name VARCHAR(100),
    check_status VARCHAR(20),        -- PASS / FAIL
    failed_row_count INT,
    check_details VARCHAR(500),
    checked_at DATETIME DEFAULT GETDATE()
);

CREATE TABLE fact_claims_quarantine (
    quarantine_id INT IDENTITY(1,1) PRIMARY KEY,
    claim_id VARCHAR(15),
    member_id VARCHAR(10),
    provider_id VARCHAR(10),
    diagnosis_code VARCHAR(10),
    claim_date DATE,
    submitted_date DATE,
    processed_date DATE,
    claim_amount DECIMAL(10,2),
    status VARCHAR(20),
    last_modified_date DATETIME,
    rejection_reason VARCHAR(200),
    quarantined_at DATETIME
);

ALTER TABLE fact_claims_quarantine ADD quarantine_status VARCHAR(20) NOT NULL DEFAULT 'OPEN';
ALTER TABLE fact_claims_quarantine ADD first_quarantined_at DATETIME NULL;
ALTER TABLE fact_claims_quarantine ADD last_checked_at DATETIME NULL;
ALTER TABLE fact_claims_quarantine ADD resolved_at DATETIME NULL;

-- Backfill existing rows using the old quarantined_at timestamp
UPDATE fact_claims_quarantine
SET first_quarantined_at = quarantined_at,
    last_checked_at = quarantined_at
WHERE first_quarantined_at IS NULL;

