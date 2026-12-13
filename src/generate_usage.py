import duckdb
import numpy as np
import pandas as pd

from common import DB_PATH, get_customer_weeks

SEED = 42

BASE_WEEKLY_EVENTS = {"Startup": 6, "SMB": 14, "Enterprise": 40}
EVENT_MIX = {"login": 0.50, "report_created": 0.25, "api_call": 0.20, "user_invited": 0.05}

DECLINE_WEEKS = 8
EARLY_WEEKS = 12
POOR_ONBOARDING_FACTOR = 0.35


def main():
    con = duckdb.connect(str(DB_PATH))
    weeks = get_customer_weeks(con)
    rng = np.random.default_rng(SEED)
    n = len(weeks)

    base = weeks["segment"].map(BASE_WEEKLY_EVENTS).to_numpy(dtype=float)
    factor = np.ones(n)

    # Usage falls before a customer cancels by choice (a signal the ML model will learn)
    weeks_left = weeks["weeks_to_end"].to_numpy()
    pre_churn = (weeks["voluntary_cancel"] & (weeks["weeks_to_end"] < DECLINE_WEEKS)).to_numpy()
    factor[pre_churn] = np.maximum(0.15, (weeks_left[pre_churn] + 1) / DECLINE_WEEKS)

    # Planted pattern 8: poor onboarding cohort uses the product much less at the start
    early_poor = (weeks["poor_cohort"] & (weeks["tenure_weeks"] <= EARLY_WEEKS)).to_numpy()
    factor[early_poor] *= POOR_ONBOARDING_FACTOR

    week_start = weeks["week_start"].to_numpy()
    last_end = weeks["last_end"].to_numpy()
    customer_id = weeks["customer_id"].to_numpy()

    frames = []
    for event_type, share in EVENT_MIX.items():
        quantity = rng.poisson(base * share * factor)
        day_offset = rng.integers(0, 7, size=n).astype("timedelta64[D]")
        event_date = week_start + day_offset

        keep = (quantity > 0) & (event_date <= last_end)
        frames.append(
            pd.DataFrame(
                {
                    "customer_id": customer_id[keep],
                    "event_date": event_date[keep],
                    "event_type": event_type,
                    "quantity": quantity[keep],
                }
            )
        )

    events = pd.concat(frames, ignore_index=True)
    events = events.sort_values(["event_date", "customer_id", "event_type"]).reset_index(drop=True)
    events.insert(0, "event_id", np.arange(1, len(events) + 1))

    con.execute("DELETE FROM usage_events")
    con.register("events_df", events)
    con.execute("INSERT INTO usage_events SELECT * FROM events_df")

    print("usage_events:", con.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0])
    print(con.execute("SELECT event_type, SUM(quantity) AS total FROM usage_events GROUP BY 1 ORDER BY 2 DESC").fetchdf())
    con.close()


if __name__ == "__main__":
    main()
