------------------------------------------------------------
-- 2️⃣ ANALYTICS PART
-- Multiple pipelines to stress chunking behaviour
------------------------------------------------------------

-- Drop old analytics objects
DROP TABLE IF EXISTS order_totals;
DROP TABLE IF EXISTS customer_summary;
DROP TABLE IF EXISTS product_sales;
DROP TABLE IF EXISTS subscription_health;
DROP TABLE IF EXISTS marketing_attribution;
DROP TABLE IF EXISTS regional_kpis;
DROP TABLE IF EXISTS product_affinity;
DROP TABLE IF EXISTS churn_watch;
DROP VIEW  IF EXISTS exec_dashboard;

------------------------------------------------------------
-- STEP 1: Order totals with customer context
------------------------------------------------------------
CREATE TABLE order_totals AS
SELECT
    o.order_id,
    o.order_date,
    o.channel,
    c.customer_id,
    c.name AS customer_name,
    c.country,
    ROUND(SUM(oi.quantity * p.price), 2) AS total_amount,
    COUNT(DISTINCT p.category_id) AS category_span
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
GROUP BY o.order_id;

------------------------------------------------------------
-- STEP 2: Customer summary (orders, spend, support signal)
------------------------------------------------------------
CREATE TABLE customer_summary AS
WITH customer_orders AS (
    SELECT
        c.customer_id,
        COUNT(DISTINCT o.order_id) AS total_orders,
        COALESCE(SUM(ot.total_amount), 0) AS total_spent,
        MIN(o.order_date) AS first_order_date,
        MAX(o.order_date) AS last_order_date
    FROM customers c
    LEFT JOIN orders o ON o.customer_id = c.customer_id
    LEFT JOIN order_totals ot ON ot.order_id = o.order_id
    GROUP BY c.customer_id
),
ticket_pressure AS (
    SELECT
        customer_id,
        COUNT(*) AS open_tickets
    FROM support_tickets
    WHERE status IN ('open')
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.name,
    c.segment,
    c.country,
    co.total_orders,
    co.total_spent,
    co.first_order_date,
    co.last_order_date,
    COALESCE(tp.open_tickets, 0) AS open_tickets
FROM customers c
LEFT JOIN customer_orders co ON co.customer_id = c.customer_id
LEFT JOIN ticket_pressure tp ON tp.customer_id = c.customer_id;

------------------------------------------------------------
-- STEP 3: Product sales & attach rates
------------------------------------------------------------
CREATE TABLE product_sales AS
SELECT
    p.product_id,
    p.product_name,
    cat.category_name,
    SUM(oi.quantity) AS total_units_sold,
    ROUND(SUM(oi.quantity * p.price), 2) AS total_revenue,
    COUNT(DISTINCT o.order_id) AS order_coverage
FROM products p
JOIN categories cat ON cat.category_id = p.category_id
LEFT JOIN order_items oi ON oi.product_id = p.product_id
LEFT JOIN orders o ON o.order_id = oi.order_id
GROUP BY p.product_id;

------------------------------------------------------------
-- STEP 4: Subscription health signals
------------------------------------------------------------
CREATE TABLE subscription_health AS
WITH latest_event AS (
    SELECT
        subscription_id,
        MAX(event_date) AS last_event_date
    FROM subscription_events
    GROUP BY subscription_id
),
event_status AS (
    SELECT
        se.subscription_id,
        se.event_type,
        ROW_NUMBER() OVER (PARTITION BY se.subscription_id ORDER BY se.event_date DESC) AS rn
    FROM subscription_events se
),
invoice_summary AS (
    SELECT
        subscription_id,
        SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) AS paid_amount,
        SUM(CASE WHEN status IN ('open', 'past_due') THEN amount ELSE 0 END) AS outstanding_amount
    FROM invoices
    GROUP BY subscription_id
)
SELECT
    s.subscription_id,
    s.customer_id,
    s.plan,
    s.start_date,
    s.status,
    le.last_event_date,
    es.event_type AS last_event_type,
    COALESCE(isum.paid_amount, 0) AS paid_amount,
    COALESCE(isum.outstanding_amount, 0) AS outstanding_amount
FROM subscriptions s
LEFT JOIN latest_event le ON le.subscription_id = s.subscription_id
LEFT JOIN event_status es ON es.subscription_id = s.subscription_id AND es.rn = 1
LEFT JOIN invoice_summary isum ON isum.subscription_id = s.subscription_id;

------------------------------------------------------------
-- STEP 5: Marketing attribution to first order after touch
------------------------------------------------------------
CREATE TABLE marketing_attribution AS
WITH ordered_touches AS (
    SELECT
        mt.customer_id,
        mt.campaign,
        mt.channel,
        mt.touch_date,
        MIN(o.order_date) AS first_order_after_touch
    FROM marketing_touches mt
    LEFT JOIN orders o ON o.customer_id = mt.customer_id AND o.order_date >= mt.touch_date
    GROUP BY mt.customer_id, mt.campaign, mt.channel, mt.touch_date
)
SELECT
    ot.customer_id,
    ot.campaign,
    ot.channel,
    ot.touch_date,
    ot.first_order_after_touch,
    CASE WHEN ot.first_order_after_touch IS NOT NULL THEN 1 ELSE 0 END AS converted,
    CASE
        WHEN ot.first_order_after_touch IS NOT NULL THEN julianday(ot.first_order_after_touch) - julianday(ot.touch_date)
        ELSE NULL
    END AS days_to_convert
FROM ordered_touches ot;

------------------------------------------------------------
-- STEP 6: Regional KPIs
------------------------------------------------------------
CREATE TABLE regional_kpis AS
SELECT
    country,
    segment,
    COUNT(DISTINCT customer_id) AS customers,
    SUM(total_spent) AS total_revenue,
    AVG(total_spent) AS avg_revenue_per_customer,
    SUM(open_tickets) AS open_tickets
FROM customer_summary
GROUP BY country, segment;

------------------------------------------------------------
-- STEP 7: Product affinity pairs (same-order co-occurrence)
------------------------------------------------------------
CREATE TABLE product_affinity AS
WITH ordered_products AS (
    SELECT
        oi.order_id,
        oi.product_id,
        p.product_name
    FROM order_items oi
    JOIN products p ON p.product_id = oi.product_id
),
pairs AS (
    SELECT
        a.product_id AS product_id_a,
        a.product_name AS product_name_a,
        b.product_id AS product_id_b,
        b.product_name AS product_name_b,
        a.order_id
    FROM ordered_products a
    JOIN ordered_products b ON a.order_id = b.order_id AND a.product_id < b.product_id
)
SELECT
    product_id_a,
    product_name_a,
    product_id_b,
    product_name_b,
    COUNT(DISTINCT order_id) AS orders_together
FROM pairs
GROUP BY product_id_a, product_name_a, product_id_b, product_name_b;

------------------------------------------------------------
-- STEP 8: Churn watchlist combining subscription + support
------------------------------------------------------------
CREATE TABLE churn_watch AS
SELECT
    sh.subscription_id,
    sh.customer_id,
    c.name AS customer_name,
    sh.plan,
    sh.status,
    sh.last_event_type,
    sh.outstanding_amount,
    COALESCE(cs.open_tickets, 0) AS open_tickets,
    CASE
        WHEN sh.status = 'cancelled' OR sh.last_event_type = 'churned' THEN 'high'
        WHEN sh.outstanding_amount > 0 OR cs.open_tickets > 0 THEN 'medium'
        ELSE 'low'
    END AS churn_risk
FROM subscription_health sh
LEFT JOIN customer_summary c ON c.customer_id = sh.customer_id
LEFT JOIN (
    SELECT customer_id, COUNT(*) AS open_tickets
    FROM support_tickets
    WHERE status = 'open'
    GROUP BY customer_id
) cs ON cs.customer_id = sh.customer_id;

------------------------------------------------------------
-- STEP 9: Executive dashboard view joining key tables
------------------------------------------------------------
CREATE VIEW exec_dashboard AS
SELECT
    cs.customer_id,
    cs.name AS customer_name,
    cs.segment,
    cs.country,
    cs.total_orders,
    cs.total_spent,
    cs.open_tickets,
    sh.plan,
    sh.status AS subscription_status,
    sh.last_event_type,
    sh.outstanding_amount,
    cw.churn_risk
FROM customer_summary cs
LEFT JOIN subscription_health sh ON sh.customer_id = cs.customer_id
LEFT JOIN churn_watch cw ON cw.subscription_id = sh.subscription_id;
