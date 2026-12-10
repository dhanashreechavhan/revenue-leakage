from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "revenue_leakage.duckdb"
SCHEMA_PATH = ROOT / "src" / "schema.sql"


def main():
    con = duckdb.connect(str(DB_PATH))
    sql_text = SCHEMA_PATH.read_text()

    for statement in sql_text.split(";"):
        if statement.strip():
            con.execute(statement)

    tables = con.execute("SHOW TABLES").fetchall()
    print("Tables created:")
    for table in tables:
        print(" -", table[0])
    con.close()


if __name__ == "__main__":
    main()
