from datetime import date
from pathlib import Path

import pandas as pd

END_DATE = date(2026, 11, 30)
POOR_ONBOARDING_MONTH = (2025, 3)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "revenue_leakage.duckdb"


def get_customer_weeks(con):
    """One row per customer per active week, with flags used by usage and tickets."""
    sql = f"""
        WITH windows AS (
            SELECT s.customer_id,
                   c.segment,
                   c.signup_date,
                   MIN(s.start_date) AS first_start,
                   CASE WHEN BOOL_OR(s.end_date IS NULL)
                        THEN DATE '{END_DATE}'
                        ELSE MAX(s.end_date) END AS last_end,
                   BOOL_OR(s.status = 'cancelled' AND s.cancel_reason <> 'payment_failed')
                        AS voluntary_cancel
            FROM subscriptions s
            JOIN customers c ON s.customer_id = c.customer_id
            GROUP BY s.customer_id, c.segment, c.signup_date
        )
        SELECT customer_id, segment, signup_date, last_end, voluntary_cancel,
               UNNEST(generate_series(first_start, last_end, INTERVAL 7 DAY)) AS week_start
        FROM windows
    """
    weeks = con.execute(sql).fetchdf()

    weeks["week_start"] = pd.to_datetime(weeks["week_start"])
    signup = pd.to_datetime(weeks["signup_date"])
    last_end = pd.to_datetime(weeks["last_end"])

    weeks["last_end"] = last_end
    weeks["voluntary_cancel"] = weeks["voluntary_cancel"].astype(bool)
    weeks["tenure_weeks"] = ((weeks["week_start"] - signup).dt.days // 7).clip(lower=0)
    weeks["weeks_to_end"] = (last_end - weeks["week_start"]).dt.days // 7
    weeks["poor_cohort"] = (signup.dt.year == POOR_ONBOARDING_MONTH[0]) & (
        signup.dt.month == POOR_ONBOARDING_MONTH[1]
    )
    return weeks
