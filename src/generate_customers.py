import random
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd
from faker import Faker

SEED = 42
N_CUSTOMERS = 10_000
START_DATE = date(2024, 1, 1)
END_DATE = date(2026, 11, 30)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "revenue_leakage.duckdb"

random.seed(SEED)
Faker.seed(SEED)
fake = Faker("en_IN")


def make_plans():
    return pd.DataFrame(
        {
            "plan_id": [1, 2, 3],
            "plan_name": ["Basic", "Pro", "Premium"],
            "monthly_price": [500, 1000, 2000],
            "is_active": [True, True, True],
        }
    )


def random_date(start, end):
    days_between = (end - start).days
    return start + timedelta(days=random.randint(0, days_between))


def make_customers(n):
    segments = ["Startup", "SMB", "Enterprise"]
    weights = [0.55, 0.35, 0.10]

    rows = []
    for customer_id in range(1, n + 1):
        rows.append(
            {
                "customer_id": customer_id,
                "company_name": fake.company(),
                "city": fake.city(),
                "country": "India",
                "segment": random.choices(segments, weights=weights)[0],
                "signup_date": random_date(START_DATE, END_DATE),
            }
        )
    return pd.DataFrame(rows)


def main():
    plans = make_plans()
    customers = make_customers(N_CUSTOMERS)

    con = duckdb.connect(str(DB_PATH))
    con.execute("DELETE FROM plans")
    con.execute("DELETE FROM customers")
    con.register("plans_df", plans)
    con.register("customers_df", customers)
    con.execute("INSERT INTO plans SELECT * FROM plans_df")
    con.execute("INSERT INTO customers SELECT * FROM customers_df")

    print("plans:", con.execute("SELECT COUNT(*) FROM plans").fetchone()[0])
    print("customers:", con.execute("SELECT COUNT(*) FROM customers").fetchone()[0])
    con.close()


if __name__ == "__main__":
    main()
