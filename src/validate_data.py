import duckdb

from common import DB_PATH


def check(con, name, sql):
    violations = con.execute(sql).fetchone()[0]
    status = "PASS" if violations == 0 else "FAIL"
    print(f"{status} - {name} (violations: {violations})")


def show(con, title, sql):
    print(f"\n--- {title} ---")
    print(con.execute(sql).fetchdf().to_string(index=False))


def main():
    con = duckdb.connect(str(DB_PATH))

    print("=== ROW COUNTS ===")
    total = 0
    for table in ["plans", "customers", "coupons", "subscriptions", "invoices",
                  "payments", "usage_events", "support_tickets"]:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        total += n
        flag = "   <-- FAIL: table is empty!" if n == 0 else ""
        print(f"{table:16s} {n:>10,}{flag}")
    print(f"{'TOTAL':16s} {total:>10,}")

    print("\n=== INTEGRITY CHECKS (a planted mess is allowed, a broken generator is not) ===")
    check(con, "customer_id is unique",
          "SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM customers")
    check(con, "subscription status values are valid",
          "SELECT COUNT(*) FROM subscriptions WHERE status NOT IN ('active','cancelled','changed')")
    check(con, "no subscription ends before it starts",
          "SELECT COUNT(*) FROM subscriptions WHERE end_date < start_date")
    check(con, "at most one active subscription per customer",
          """SELECT COUNT(*) FROM (SELECT customer_id FROM subscriptions
             WHERE status = 'active' GROUP BY customer_id HAVING COUNT(*) > 1)""")
    check(con, "every subscription points to a real customer",
          """SELECT COUNT(*) FROM subscriptions s
             LEFT JOIN customers c ON s.customer_id = c.customer_id WHERE c.customer_id IS NULL""")
    check(con, "every invoice points to a real subscription",
          """SELECT COUNT(*) FROM invoices i
             LEFT JOIN subscriptions s ON i.subscription_id = s.subscription_id
             WHERE s.subscription_id IS NULL""")
    check(con, "every payment points to a real invoice",
          """SELECT COUNT(*) FROM payments p
             LEFT JOIN invoices i ON p.invoice_id = i.invoice_id WHERE i.invoice_id IS NULL""")
    check(con, "no invoice is dated after its subscription ended",
          """SELECT COUNT(*) FROM invoices i
             JOIN subscriptions s ON i.subscription_id = s.subscription_id
             WHERE s.end_date IS NOT NULL AND i.invoice_date >= s.end_date""")
    check(con, "every usage event points to a real customer",
          """SELECT COUNT(*) FROM usage_events e
             LEFT JOIN customers c ON e.customer_id = c.customer_id WHERE c.customer_id IS NULL""")
    check(con, "every ticket points to a real customer",
          """SELECT COUNT(*) FROM support_tickets t
             LEFT JOIN customers c ON t.customer_id = c.customer_id WHERE c.customer_id IS NULL""")

    print("\n=== CAN WE SEE THE PLANTED PROBLEMS? (answer key: docs/answer_key.md) ===")

    show(con, "1. Poor onboarding cohort: % cancelled within 90 days of signup, by signup month",
         """
         SELECT DATE_TRUNC('month', c.signup_date) AS signup_month,
                COUNT(DISTINCT c.customer_id) AS customers,
                ROUND(100.0 * COUNT(DISTINCT CASE WHEN s.status = 'cancelled'
                      AND s.end_date <= c.signup_date + 90 THEN c.customer_id END)
                      / COUNT(DISTINCT c.customer_id), 1) AS pct_cancelled_90d
         FROM customers c JOIN subscriptions s ON s.customer_id = c.customer_id
         WHERE c.signup_date BETWEEN DATE '2025-01-01' AND DATE '2025-06-30'
         GROUP BY 1 ORDER BY 1
         """)

    show(con, "2. Retry bug: unpaid invoices by month",
         """
         SELECT DATE_TRUNC('month', invoice_date) AS month,
                COUNT(*) AS invoices,
                SUM(CASE WHEN status = 'unpaid' THEN 1 ELSE 0 END) AS unpaid
         FROM invoices
         WHERE invoice_date BETWEEN DATE '2025-03-01' AND DATE '2025-12-31'
         GROUP BY 1 ORDER BY 1
         """)

    show(con, "3. Coupon abuse: discount as % of billed amount, by segment",
         """
         SELECT c.segment,
                ROUND(100.0 * SUM(i.discount_amount) / SUM(i.amount_before_discount), 2) AS discount_pct
         FROM invoices i JOIN customers c ON i.customer_id = c.customer_id
         GROUP BY c.segment
         """)

    show(con, "4 and 5. Duplicate invoices and billing errors",
         """
         SELECT
           (SELECT COUNT(*) FROM (SELECT subscription_id, invoice_date FROM invoices
                                  GROUP BY 1, 2 HAVING COUNT(*) > 1)) AS duplicate_invoice_pairs,
           (SELECT COUNT(*) FROM invoices i
              JOIN subscriptions s ON i.subscription_id = s.subscription_id
              JOIN plans p ON s.plan_id = p.plan_id
              WHERE i.amount_before_discount <> p.monthly_price) AS wrongly_billed_invoices
         """)

    show(con, "6. Silent downgrades: plan downgrades by segment, before and after 1 Jun 2025",
         """
         WITH changes AS (
             SELECT c.segment, s.start_date, s.plan_id,
                    LAG(s.plan_id) OVER (PARTITION BY s.customer_id ORDER BY s.start_date) AS prev_plan
             FROM subscriptions s JOIN customers c ON s.customer_id = c.customer_id
         )
         SELECT segment,
                CASE WHEN start_date >= DATE '2025-06-01' THEN 'after Jun 2025'
                     ELSE 'before Jun 2025' END AS period,
                COUNT(*) FILTER (WHERE plan_id < prev_plan) AS downgrades
         FROM changes WHERE prev_plan IS NOT NULL
         GROUP BY 1, 2 ORDER BY 1, 2
         """)

    show(con, "7. Cancellation reasons (payment_failed = involuntary churn)",
         """
         SELECT cancel_reason, COUNT(*) AS cancellations
         FROM subscriptions WHERE status = 'cancelled'
         GROUP BY 1 ORDER BY 2 DESC
         """)

    show(con, "8. Footprint: usage and tickets per customer in first 90 days, by signup month",
         """
         SELECT DATE_TRUNC('month', c.signup_date) AS signup_month,
                ROUND(1.0 * COALESCE(SUM(e.quantity), 0) / COUNT(DISTINCT c.customer_id), 1) AS usage_per_customer
         FROM customers c
         LEFT JOIN usage_events e ON e.customer_id = c.customer_id
              AND e.event_date < c.signup_date + 90
         WHERE c.signup_date BETWEEN DATE '2025-01-01' AND DATE '2025-06-30'
         GROUP BY 1 ORDER BY 1
         """)

    con.close()


if __name__ == "__main__":
    main()
