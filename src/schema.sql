-- Raw layer tables for the SaaS revenue leakage project.
-- Keys are written as comments on purpose (see explanation in chat).

CREATE OR REPLACE TABLE plans (
    plan_id          INTEGER,   -- key
    plan_name        VARCHAR,
    monthly_price    INTEGER,
    is_active        BOOLEAN
);

CREATE OR REPLACE TABLE customers (
    customer_id      INTEGER,   -- key
    company_name     VARCHAR,
    city             VARCHAR,
    country          VARCHAR,
    segment          VARCHAR,
    signup_date      DATE
);

CREATE OR REPLACE TABLE coupons (
    coupon_id        INTEGER,   -- key
    coupon_code      VARCHAR,
    discount_percent INTEGER,
    valid_from       DATE,
    valid_to         DATE
);

CREATE OR REPLACE TABLE subscriptions (
    subscription_id  INTEGER,   -- key
    customer_id      INTEGER,   -- points to customers
    plan_id          INTEGER,   -- points to plans
    status           VARCHAR,
    start_date       DATE,
    end_date         DATE,
    cancel_reason    VARCHAR
);

CREATE OR REPLACE TABLE invoices (
    invoice_id            INTEGER,   -- key
    subscription_id       INTEGER,   -- points to subscriptions
    customer_id           INTEGER,   -- points to customers
    coupon_id             INTEGER,   -- points to coupons, can be empty
    invoice_date          DATE,
    amount_before_discount INTEGER,
    discount_amount       INTEGER,
    amount_due            INTEGER,
    status                VARCHAR
);

CREATE OR REPLACE TABLE payments (
    payment_id       INTEGER,   -- key
    invoice_id       INTEGER,   -- points to invoices
    attempt_number   INTEGER,
    payment_date     DATE,
    amount           INTEGER,
    status           VARCHAR,
    failure_reason   VARCHAR
);

CREATE OR REPLACE TABLE usage_events (
    event_id         INTEGER,   -- key
    customer_id      INTEGER,   -- points to customers
    event_date       DATE,
    event_type       VARCHAR,
    quantity         INTEGER
);

CREATE OR REPLACE TABLE support_tickets (
    ticket_id        INTEGER,   -- key
    customer_id      INTEGER,   -- points to customers
    created_at       TIMESTAMP,
    category         VARCHAR,
    priority         VARCHAR,
    resolved_at      TIMESTAMP
);
