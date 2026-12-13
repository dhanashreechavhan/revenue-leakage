import calendar
import random
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

SEED = 42
END_DATE = date(2026, 11, 30)

START_PLAN_WEIGHTS = {
    "Startup": [0.70, 0.25, 0.05],
    "SMB": [0.20, 0.60, 0.20],
    "Enterprise": [0.00, 0.20, 0.80],
}
MONTHLY_CHURN = {"Startup": 0.035, "SMB": 0.020, "Enterprise": 0.010}
UPGRADE_PROB = 0.015
DOWNGRADE_PROB = 0.010
CANCEL_REASONS = ["too expensive", "missing features", "switched competitor", "no longer needed"]

# Planted pattern 1: poor onboarding cohort
POOR_ONBOARDING_MONTH = (2025, 3)
POOR_ONBOARDING_MULTIPLIER = 4

# Planted pattern 6: silent downgrades
SILENT_DOWNGRADE_SEGMENT = "SMB"
SILENT_DOWNGRADE_START = date(2025, 6, 1)
SILENT_DOWNGRADE_PROB = 0.06

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "revenue_leakage.duckdb"

random.seed(SEED)


def add_months(d, months):
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def build_subscriptions(customers):
    rows = []
    next_id = 1

    def add_row(customer_id, plan_id, status, start, end, reason):
        nonlocal next_id
        rows.append(
            {
                "subscription_id": next_id,
                "customer_id": customer_id,
                "plan_id": plan_id,
                "status": status,
                "start_date": start,
                "end_date": end,
                "cancel_reason": reason,
            }
        )
        next_id += 1

    for cust in customers.itertuples():
        signup = pd.to_datetime(cust.signup_date).date()
        plan_id = random.choices([1, 2, 3], weights=START_PLAN_WEIGHTS[cust.segment])[0]
        period_start = signup
        poor_cohort = (signup.year, signup.month) == POOR_ONBOARDING_MONTH
        month_no = 0

        while True:
            month_no += 1
            next_check = add_months(signup, month_no)

            if next_check > END_DATE:
                add_row(cust.customer_id, plan_id, "active", period_start, None, None)
                break

            churn_p = MONTHLY_CHURN[cust.segment]
            if poor_cohort and month_no <= 3:
                churn_p *= POOR_ONBOARDING_MULTIPLIER

            downgrade_p = DOWNGRADE_PROB
            if cust.segment == SILENT_DOWNGRADE_SEGMENT and next_check >= SILENT_DOWNGRADE_START:
                downgrade_p = SILENT_DOWNGRADE_PROB

            roll = random.random()

            if roll < churn_p:
                reason = random.choice(CANCEL_REASONS)
                add_row(cust.customer_id, plan_id, "cancelled", period_start, next_check, reason)
                break
            elif roll < churn_p + UPGRADE_PROB:
                if plan_id < 3:
                    add_row(cust.customer_id, plan_id, "changed", period_start, next_check, None)
                    plan_id += 1
                    period_start = next_check
            elif roll < churn_p + UPGRADE_PROB + downgrade_p:
                if plan_id > 1:
                    add_row(cust.customer_id, plan_id, "changed", period_start, next_check, None)
                    plan_id -= 1
                    period_start = next_check

    return pd.DataFrame(rows)


def main():
    con = duckdb.connect(str(DB_PATH))
    customers = con.execute("SELECT * FROM customers ORDER BY customer_id").fetchdf()

    subs = build_subscriptions(customers)
    subs["start_date"] = pd.to_datetime(subs["start_date"])
    subs["end_date"] = pd.to_datetime(subs["end_date"])

    con.execute("DELETE FROM subscriptions")
    con.register("subs_df", subs)
    con.execute("INSERT INTO subscriptions SELECT * FROM subs_df")

    print("subscription rows:", con.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0])
    print(con.execute("SELECT status, COUNT(*) AS rows_count FROM subscriptions GROUP BY status").fetchdf())
    con.close()


if __name__ == "__main__":
    main()