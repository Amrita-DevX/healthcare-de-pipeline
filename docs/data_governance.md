# Data Governance — PII Handling

## Sensitive fields identified
- dim_member: first_name, last_name, date_of_birth, ssn

## SQL Server (operational layer)
Applied native Dynamic Data Masking on `ssn` and `last_name` in dim_member.
Users without explicit UNMASK permission see masked values; the table owner
and any explicitly granted roles see real values. Tested by creating a
restricted test user and confirming masked output.

## BigQuery (analytical layer)
- dim_member_secure: base table with a one-way SHA256 hash of identifying
  fields (member_hash), used for joins/matching without exposing raw PII.
- dim_member_masked: a view exposing only non-identifying and partially
  masked fields, intended for general analyst/BI access.

## Access control intent (not fully implemented in this sandbox project)
In a production environment, this would be enforced via IAM: the DE/governance
role would have access to the base dim_member_secure table, while broader
analyst roles would only be granted SELECT on dim_member_masked. BigQuery
column-level security via Data Catalog policy tags would be the more complete
solution at scale, but requires setup beyond this project's sandbox scope.