import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus

# SQL Server Connection
server = "localhost,1433"
database = "HealthcareClaimsDB"
username = "sa"
password = "A1!bCcDe@1999"   # Replace with your actual password

connection_string = quote_plus(
    f"DRIVER={{ODBC Driver 18 for SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
    f"TrustServerCertificate=yes;"
)

engine = create_engine(f"mssql+pyodbc:///?odbc_connect={connection_string}")

# Read CSV
csv_path = r"C:\Users\amrit\Data Eng\healthcare-de-pipeline\data\synthetic\fact_claims.csv"
df = pd.read_csv(csv_path)

# Load into staging table
df.to_sql(
    "fact_claims_staging",
    con=engine,
    if_exists="append",
    index=False
)

print(f" Loaded {len(df)} rows into fact_claims_staging")