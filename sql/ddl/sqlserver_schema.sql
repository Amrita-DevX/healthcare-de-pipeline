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

ALTER TABLE  HealthcareClaimsDB..dim_member ADD ssn VARCHAR(11) NULL;

-- Populate with fake but realistic-looking SSNs for testing
UPDATE HealthcareClaimsDB..dim_member
SET ssn = FORMAT(ABS(CHECKSUM(NEWID())) % 900 + 100, '000') + '-' +
          FORMAT(ABS(CHECKSUM(NEWID())) % 90 + 10, '00') + '-' +
          FORMAT(ABS(CHECKSUM(NEWID())) % 9000 + 1000, '0000');


 ALTER TABLE HealthcareClaimsDB..dim_member
ALTER COLUMN ssn ADD MASKED WITH (FUNCTION = 'partial(0,"XXX-XX-",4)');

ALTER TABLE HealthcareClaimsDB..dim_member
ALTER COLUMN last_name ADD MASKED WITH (FUNCTION = 'partial(1,"XXXXX",0)');


-- As the table owner/admin (dbo), you'll see real values:
SELECT member_id, first_name, last_name, ssn FROM HealthcareClaimsDB..dim_member;

-- Now create a restricted test user with no UNMASK permission:
USE HealthcareClaimsDB;
GO

CREATE USER test_analyst WITHOUT LOGIN;
GO

-- 2. Grant SELECT on the specific table
GRANT SELECT ON dbo.dim_member TO test_analyst;
GO

EXECUTE AS USER = 'test_analyst';
SELECT member_id, first_name, last_name, ssn FROM HealthcareClaimsDB..dim_member;  -- SSN/last_name now show masked
REVERT;


