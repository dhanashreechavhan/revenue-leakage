import duckdb
import numpy as np
import pandas as pd

from common import DB_PATH, get_customer_weeks

SEED = 42

BASE_TICKET_RATE = {"Startup": 0.03, "SMB": 0.05, "Enterprise": 0.10}
EARLY_WEEKS = 12
POOR_ONBOARDING_TICKET_FACTOR = 3.0
PRE_CHURN_WEEKS = 8
PRE_CHURN_TICKET_FACTOR = 2.5

CATEGORIES = ["billing", "bug", "how_to", "feature_request", "onboarding"]
NORMAL_P = [0.25, 0.30, 0.25, 0.15, 0.05]
POOR_EARLY_P = [0.10, 0.15, 0.20, 0.05, 0.50]
PRIORITIES = ["low", "medium", "high"]
PRIORITY_P = [0.50, 0.35, 0.15]
RESOLVE_HOURS = {"low": 40, "medium": 20, "high": 6}
UNRESOLVED_SHARE = 0.03


def main():
    con = duckdb.connect(str(DB_PATH))
    weeks = get_customer_weeks(con)
    rng = np.random.default_rng(SEED)
    n = len(weeks)

    rate = weeks["segment"].map(BASE_TICKET_RATE).to_numpy(dtype=float)
    early_poor = (weeks["poor_cohort"] & (weeks["tenure_weeks"] <= EARLY_WEEKS)).to_numpy()
    pre_churn = (weeks["voluntary_cancel"] & (weeks["weeks_to_end"] < PRE_CHURN_WEEKS)).to_numpy()
    rate = rate * np.where(early_poor, POOR_ONBOARDING_TICKET_FACTOR, 1.0)
    rate = rate * np.where(pre_churn, PRE_CHURN_TICKET_FACTOR, 1.0)

    counts = rng.poisson(rate)
    idx = np.repeat(np.arange(n), counts)

    week_start = weeks["week_start"].to_numpy()
    last_end = weeks["last_end"].to_numpy()
    customer_id = weeks["customer_id"].to_numpy()

    seconds = rng.integers(0, 7 * 24 * 3600, size=len(idx))
    created_at = week_start[idx] + seconds.astype("timedelta64[s]")

    keep = created_at < last_end[idx] + np.timedelta64(1, "D")
    idx = idx[keep]
    created_at = created_at[keep]
    m = len(idx)

    flag = early_poor[idx]
    category = np.where(
        flag,
        rng.choice(CATEGORIES, size=m, p=POOR_EARLY_P),
        rng.choice(CATEGORIES, size=m, p=NORMAL_P),
    )
    priority = rng.choice(PRIORITIES, size=m, p=PRIORITY_P)

    scale = pd.Series(priority).map(RESOLVE_HOURS).to_numpy(dtype=float)
    hours = rng.exponential(scale)
    resolved_at = pd.Series(created_at + (hours * 3600).astype("int64").astype("timedelta64[s]"))
    unresolved = rng.random(m) < UNRESOLVED_SHARE
    resolved_at[unresolved] = pd.NaT

    tickets = pd.DataFrame(
        {
            "customer_id": customer_id[idx],
            "created_at": created_at,
            "category": category,
            "priority": priority,
            "resolved_at": resolved_at.to_numpy(),
        }
    )
    tickets = tickets.sort_values(["created_at", "customer_id"]).reset_index(drop=True)
    tickets.insert(0, "ticket_id", np.arange(1, len(tickets) + 1))

    con.execute("DELETE FROM support_tickets")
    con.register("tickets_df", tickets)
    con.execute("INSERT INTO support_tickets SELECT * FROM tickets_df")

    print("support_tickets:", con.execute("SELECT COUNT(*) FROM support_tickets").fetchone()[0])
    print(con.execute("SELECT category, COUNT(*) AS tickets FROM support_tickets GROUP BY 1 ORDER BY 2 DESC").fetchdf())
    con.close()


if __name__ == "__main__":
    main()
