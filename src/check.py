import duckdb

con = duckdb.connect("data/revenue_leakage.duckdb")

print(con.execute("""
    SELECT segment, COUNT(*) AS customers
    FROM customers
    GROUP BY segment
    ORDER BY customers DESC
""").fetchdf())

print(con.execute("""
    SELECT MIN(signup_date) AS first_signup, MAX(signup_date) AS last_signup
    FROM customers
""").fetchdf())
