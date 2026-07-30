import pyodbc

server = "localhost,1433"
database = "HealthcareClaimsDB"
username = "sa"
password = "A1!bCcDe@1999"  # Replace with your SA password

conn = pyodbc.connect(
    f"DRIVER={{ODBC Driver 18 for SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
    "TrustServerCertificate=yes;"
)

print("Connected successfully!")

conn.close()