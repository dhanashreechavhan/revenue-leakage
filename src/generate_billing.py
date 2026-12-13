import calendar
import random
from datetime import date, timedelta
from itertools import count
from pathlib import Path

import duckdb
import pandas as pd

SEED = 42
END_DATE = date(2026, 11, 30)

# Normal behaviour
FIRST_ATTEMPT_FAIL = 0.06
RETRY_FAIL = 0.40
RETRY_DAYS = [0, 3, 7, 14]
REFUND_RATE = 0.01
NORMAL_COUPON_SHARE = 0.15
NORMAL_COUPON_INVOICES = 3

# Planted problems
RETRY_BUG_START = date(2025, 6, 1)
RETRY_BUG_END = date(2025, 9, 30)
ABUSE_SEGMENT = "Startup"
ABUSE_SHARE = 0.25
ABUSE_COUPON_ID = 5
DUPLICATE_RATE = 0.01
DUPLICATE_REFUND_SHARE = 0.60
BILLING_ERROR_RATE = 0.02

FAILURE_REASONS = ["card_declined", "insufficient_funds", "expired_card"]

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "revenue_leakage.duckdb"

random.seed(SEED)


def add_months(d, months):
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def month_diff(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month)


def make_coupons():
    return pd.DataFrame(
        {
            "coupon_id": [1, 2, 3, 4, 5],
            "coupon_code": ["WELCOME10", "WELCOME20", "FESTIVE15", "PARTNER25", "FRIENDS40"],
            "discount_percent": [10, 20, 15, 25, 40],
            "valid_from": [date(2024, 1, 1)] * 5,
            "valid_to": [date(2026, 12, 31)] * 5,
        }
    )


def make_payments(inv, is_duplicate, payment_ids):
    amount = inv["amount_due"]
    first_date = inv["invoice_date"]
    rows = []

    def row(attempt, pay_date, status, reason=None):
        return {
            "payment_id": next(payment_ids),
            "invoice_id": inv["invoice_id"],
            "attempt_number": attempt,
            "payment_date": pay_date,
            "amount": amount,
            "status": status,
            "failure_reason": reason,
        }

    if is_duplicate:
        if random.random() < DUPLICATE_REFUND_SHARE:
            return [row(1, first_date, "refunded")], "refunded"
        return [row(1, first_date, "success")], "paid"

    retries_off = RETRY_BUG_START <= first_date <= RETRY_BUG_END

    for attempt, offset in enumerate(RETRY_DAYS, start=1):
        pay_date = first_date + timedelta(days=offset)
        if pay_date > END_DATE:
            break

        fail_p = FIRST_ATTEMPT_FAIL if attempt == 1 else RETRY_FAIL
        if random.random() < fail_p:
            rows.append(row(attempt, pay_date, "failed", random.choice(FAILURE_REASONS)))
            if retries_off:
                break
            continue

        if random.random() < REFUND_RATE:
            rows.append(row(attempt, pay_date, "refunded"))
            return rows, "refunded"

        rows.append(row(attempt, pay_date, "success"))
        return rows, "paid"

    return rows, "unpaid"


def build_billing(subs, customers, plans, coupons):
    price = {int(p): int(v) for p, v in zip(plans["plan_id"], plans["monthly_price"])}
    discount_pct = {int(c): int(v) for c, v in zip(coupons["coupon_id"], coupons["discount_percent"])}
    signup = {r.customer_id: pd.to_datetime(r.signup_date).date() for r in customers.itertuples()}

    coupon_plan = {}
    for r in customers.itertuples():
        if r.segment == ABUSE_SEGMENT and random.random() < ABUSE_SHARE:
            coupon_plan[r.customer_id] = ("abuse", ABUSE_COUPON_ID)
        elif random.random() < NORMAL_COUPON_SHARE:
            coupon_plan[r.customer_id] = ("normal", random.choice([1, 2, 3, 4]))

    invoice_ids = count(1)
    payment_ids = count(1)
    invoices, payments = [], []

    for s in subs.itertuples():
        sg = signup[s.customer_id]
        start = pd.to_datetime(s.start_date).date()
        m_start = month_diff(sg, start)

        if pd.isna(s.end_date):
            m_last = month_diff(sg, END_DATE)
            if add_months(sg, m_last) > END_DATE:
                m_last -= 1
            m_stop = m_last + 1
        else:
            m_stop = month_diff(sg, pd.to_datetime(s.end_date).date())

        plan_id = int(s.plan_id)

        for m in range(m_start, m_stop):
            invoice_date = add_months(sg, m)

            billed = price[plan_id]
            if plan_id > 1 and random.random() < BILLING_ERROR_RATE:
                billed = price[plan_id - 1]

            coupon_id, pct = None, 0
            choice = coupon_plan.get(s.customer_id)
            if choice is not None:
                kind, cid = choice
                if kind == "abuse" or m < NORMAL_COUPON_INVOICES:
                    coupon_id, pct = cid, discount_pct[cid]

            discount = int(round(billed * pct / 100))

            invoice = {
                "invoice_id": None,
                "subscription_id": int(s.subscription_id),
                "customer_id": int(s.customer_id),
                "coupon_id": coupon_id,
                "invoice_date": invoice_date,
                "amount_before_discount": billed,
                "discount_amount": discount,
                "amount_due": billed - discount,
                "status": None,
            }

            versions = [(invoice, False)]
            if random.random() < DUPLICATE_RATE:
                versions.append((dict(invoice), True))

            for inv, is_duplicate in versions:
                inv["invoice_id"] = next(invoice_ids)
                pay_rows, final_status = make_payments(inv, is_duplicate, payment_ids)
                inv["status"] = final_status
                invoices.append(inv)
                payments.extend(pay_rows)

    return invoices, payments


def main():
    con = duckdb.connect(str(DB_PATH))
    customers = con.execute("SELECT * FROM customers ORDER BY customer_id").fetchdf()
    plans = con.execute("SELECT * FROM plans").fetchdf()
    subs = con.execute("SELECT * FROM subscriptions ORDER BY subscription_id").fetchdf()
    coupons = make_coupons()

    invoices, payments = build_billing(subs, customers, plans, coupons)
    invoices_df = pd.DataFrame(invoices)
    payments_df = pd.DataFrame(payments)

    invoices_df["invoice_date"] = pd.to_datetime(invoices_df["invoice_date"])
    invoices_df["coupon_id"] = invoices_df["coupon_id"].astype("Int64")
    payments_df["payment_date"] = pd.to_datetime(payments_df["payment_date"])
    coupons["valid_from"] = pd.to_datetime(coupons["valid_from"])
    coupons["valid_to"] = pd.to_datetime(coupons["valid_to"])

    for table in ["coupons", "invoices", "payments"]:
        con.execute(f"DELETE FROM {table}")

    con.register("coupons_df", coupons)
    con.register("invoices_df", invoices_df)
    con.register("payments_df", payments_df)
    con.execute("INSERT INTO coupons SELECT * FROM coupons_df")
    con.execute("INSERT INTO invoices SELECT * FROM invoices_df")
    con.execute("INSERT INTO payments SELECT * FROM payments_df")

    for table in ["coupons", "invoices", "payments"]:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table}: {n}")

    print(con.execute("SELECT status, COUNT(*) AS invoices FROM invoices GROUP BY status").fetchdf())

    print("\nUnpaid invoices by month (look at mid 2025):")
    print(
        con.execute(
            """
            SELECT DATE_TRUNC('month', invoice_date) AS month,
                   COUNT(*) AS invoices,
                   SUM(CASE WHEN status = 'unpaid' THEN 1 ELSE 0 END) AS unpaid
            FROM invoices
            WHERE invoice_date BETWEEN DATE '2025-03-01' AND DATE '2025-12-31'
            GROUP BY 1
            ORDER BY 1
            """
        ).fetchdf()
    )

    print("\nDiscount as % of billed amount, by segment:")
    print(
        con.execute(
            """
            SELECT c.segment,
                   ROUND(100.0 * SUM(i.discount_amount) / SUM(i.amount_before_discount), 2) AS discount_pct
            FROM invoices i
            JOIN customers c ON i.customer_id = c.customer_id
            GROUP BY c.segment
            """
        ).fetchdf()
    )
    con.close()


if __name__ == "__main__":
    main()