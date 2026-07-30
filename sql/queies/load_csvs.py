import os
import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus

# ----------------------------
# SQL Server Connection
# ----------------------------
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

# Folder containing CSV files
csv_folder = r"C:\Users\amrit\Data Eng\healthcare-de-pipeline\data\synthetic"

# Load every CSV in the folder
for file in os.listdir(csv_folder):

    if file.endswith(".csv"):

        table_name = os.path.splitext(file)[0]

        file_path = os.path.join(csv_folder, file)

        print(f"Loading {table_name}...")

        df = pd.read_csv(file_path)

        df.to_sql(
            table_name,
            engine,
            if_exists="append",
            index=False
        )

        print(f"Inserted {len(df)} rows into {table_name}")

print("\nAll CSV files imported successfully!")