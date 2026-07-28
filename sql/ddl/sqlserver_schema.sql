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