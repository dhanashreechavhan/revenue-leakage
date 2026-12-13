import duckdb
import pandas as pd

from common import DB_PATH, END_DATE

SEED = 42
INVOLUNTARY_SHARE = 0.60
GRACE_DAYS = 14


def main():
    con = duckdb.connect(str(DB_PATH))

    candidates = con.execute(
        f"""
        SELECT customer_id, MIN(invoice_date) + {GRACE_DAYS} AS churn_date
        FROM invoices
        WHERE status = 'unpaid'
        GROUP BY customer_id
        ORDER BY customer_id
        """
    ).fetchdf()
    candidates["churn_date"] = pd.to_datetime(candidates["churn_date"])
    candidates = candidates[candidates["churn_date"] <= pd.Timestamp(END_DATE)]

    chosen = candidates.sample(frac=INVOLUNTARY_SHARE, random_state=SEED)
    con.register("chosen", chosen)

    con.execute(
        """
        DELETE FROM payments WHERE invoice_id IN (
            SELECT i.invoice_id FROM invoices i
            JOIN chosen c ON i.customer_id = c.customer_id
            WHERE i.invoice_date > c.churn_date
        )
        """
    )
    con.execute(
        """
        DELETE FROM invoices WHERE invoice_id IN (
            SELECT i.invoice_id FROM invoices i
            JOIN chosen c ON i.customer_id = c.customer_id
            WHERE i.invoice_date > c.churn_date
        )
        """
    )
    con.execute(
        """
        DELETE FROM subscriptions
        WHERE EXISTS (
            SELECT 1 FROM chosen c
            WHERE c.customer_id = subscriptions.customer_id
              AND subscriptions.start_date >= c.churn_date
        )
        """
    )
    con.execute(
        """
        UPDATE subscriptions
        SET status = 'cancelled',
            end_date = CAST(c.churn_date AS DATE),
            cancel_reason = 'payment_failed'
        FROM chosen c
        WHERE subscriptions.customer_id = c.customer_id
          AND subscriptions.start_date < c.churn_date
          AND (subscriptions.end_date IS NULL OR subscriptions.end_date >= c.churn_date)
        """
    )

    print("customers with an unpaid invoice (candidates):", len(candidates))
    print("customers churned involuntarily (chosen):", len(chosen))
    print(
        "subscriptions now cancelled for payment_failed:",
        con.execute("SELECT COUNT(*) FROM subscriptions WHERE cancel_reason = 'payment_failed'").fetchone()[0],
    )
    con.close()


if __name__ == "__main__":
    main()
