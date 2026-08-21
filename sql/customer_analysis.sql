-- ============================================================================
-- customer_analysis.sql — Customer analytics
-- ============================================================================
-- Definitions (documented for the interview):
--   Active customer  = placed >= 1 order (any status)
--   Repeat customer  = placed  > 1 order
--   New customer     = first order falls in the reporting month (acquisition)
--   Returning        = had an order in the month, but first order was earlier

-- ----------------------------------------------------------------------------
-- 1. CUSTOMER BASE OVERVIEW
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS registered_customers
FROM customers;

SELECT COUNT(*) FILTER (WHERE order_count > 0)                AS active_customers,
       COUNT(*) FILTER (WHERE order_count > 1)                AS repeat_customers,
       COUNT(*) FILTER (WHERE order_count = 0)                AS never_ordered,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_count > 0)
                    / COUNT(*), 1)                            AS activation_rate_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_count > 1)
                    / NULLIF(COUNT(*) FILTER (WHERE order_count > 0), 0), 1)
                                                              AS repeat_rate_pct
FROM customers;

-- ----------------------------------------------------------------------------
-- 2. NEW vs RETURNING CUSTOMERS PER MONTH
--    (first-order date = acquisition date; ROW_NUMBER finds the first order)
-- ----------------------------------------------------------------------------
WITH first_order AS (
    SELECT customer_id, order_date,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date, order_id) AS rn
    FROM orders
),
acquisition AS (
    SELECT customer_id, order_date AS first_order_date
    FROM first_order
    WHERE rn = 1
),
monthly AS (
    SELECT date_trunc('month', o.order_date) AS m,
           o.customer_id,
           a.first_order_date
    FROM orders o
    JOIN acquisition a USING (customer_id)
)
SELECT to_char(m, 'YYYY-MM') AS month,
       COUNT(DISTINCT customer_id)
           FILTER (WHERE date_trunc('month', first_order_date) = m) AS new_customers,
       COUNT(DISTINCT customer_id)
           FILTER (WHERE date_trunc('month', first_order_date) < m) AS returning_customers
FROM monthly
GROUP BY 1
ORDER BY 1;

-- ----------------------------------------------------------------------------
-- 3. TOP 10 CUSTOMERS BY REVENUE (RANK handles ties)
-- ----------------------------------------------------------------------------
SELECT c.customer_id,
       c.country,
       c.customer_segment,
       ROUND(SUM(i.net_revenue), 2)          AS total_revenue,
       COUNT(DISTINCT o.order_id)            AS orders,
       RANK() OVER (ORDER BY SUM(i.net_revenue) DESC) AS revenue_rank
FROM order_items i
JOIN orders o    USING (order_id)
JOIN customers c USING (customer_id)
WHERE o.is_revenue
GROUP BY c.customer_id, c.country, c.customer_segment
ORDER BY total_revenue DESC
LIMIT 10;

-- ----------------------------------------------------------------------------
-- 4. CUSTOMER REVENUE CONCENTRATION (Pareto) — revenue share by quintile
-- ----------------------------------------------------------------------------
WITH cust_rev AS (
    SELECT c.customer_id,
           SUM(i.net_revenue) AS rev
    FROM order_items i
    JOIN orders o    USING (order_id)
    JOIN customers c USING (customer_id)
    WHERE o.is_revenue
    GROUP BY c.customer_id
),
tiered AS (
    SELECT customer_id, rev,
           NTILE(5) OVER (ORDER BY rev DESC) AS quintile
    FROM cust_rev
)
SELECT quintile,
       COUNT(*)                              AS customers,
       ROUND(SUM(rev), 2)                    AS revenue,
       ROUND(100.0 * SUM(rev) / SUM(SUM(rev)) OVER (), 1) AS revenue_share_pct
FROM tiered
GROUP BY quintile
ORDER BY quintile;

-- ----------------------------------------------------------------------------
-- 5. AVERAGE CUSTOMER VALUE (ACV) & spending distribution
-- ----------------------------------------------------------------------------
WITH cust_rev AS (
    SELECT c.customer_id,
           SUM(i.net_revenue)   AS lifetime_revenue,
           COUNT(DISTINCT o.order_id) AS n_orders
    FROM order_items i
    JOIN orders o    USING (order_id)
    JOIN customers c USING (customer_id)
    WHERE o.is_revenue
    GROUP BY c.customer_id
)
SELECT ROUND(AVG(lifetime_revenue), 2)    AS avg_customer_value,
       ROUND(AVG(n_orders), 2)            AS avg_orders_per_customer,
       ROUND(AVG(lifetime_revenue / NULLIF(n_orders, 0)), 2) AS avg_order_value_per_customer,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY lifetime_revenue))::numeric, 2)
                                          AS median_customer_value
FROM cust_rev;

-- ----------------------------------------------------------------------------
-- 6. REPEAT CUSTOMERS BY SEGMENT (who is most loyal?)
-- ----------------------------------------------------------------------------
SELECT customer_segment,
       COUNT(*)                                    AS customers,
       COUNT(*) FILTER (WHERE order_count > 1)     AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_count > 1)
                    / NULLIF(COUNT(*), 0), 1)      AS repeat_rate_pct
FROM customers
GROUP BY customer_segment
ORDER BY customers DESC;
