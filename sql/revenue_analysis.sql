-- ============================================================================
-- revenue_analysis.sql — Revenue & Order analytics
-- ============================================================================
-- All revenue figures use NET REVENUE (gross - discount) and only count
-- revenue-generating orders (is_revenue = TRUE), i.e. exclude Cancelled/Returned.

-- ----------------------------------------------------------------------------
-- 1. TOTAL REVENUE — headline KPI
-- ----------------------------------------------------------------------------
SELECT ROUND(SUM(i.net_revenue), 2)                              AS total_net_revenue,
       COUNT(DISTINCT o.order_id)                                AS revenue_orders,
       ROUND(SUM(i.net_revenue) / COUNT(DISTINCT o.order_id), 2) AS avg_order_value
FROM order_items i
JOIN orders o USING (order_id)
WHERE o.is_revenue;

-- ----------------------------------------------------------------------------
-- 2. MONTHLY REVENUE TREND (with 3-month moving average — AVG OVER)
-- ----------------------------------------------------------------------------
WITH monthly AS (
    SELECT date_trunc('month', o.order_date)   AS m,
           ROUND(SUM(i.net_revenue), 2)        AS revenue
    FROM orders o
    JOIN order_items i USING (order_id)
    WHERE o.is_revenue
    GROUP BY 1
)
SELECT to_char(m, 'YYYY-MM')          AS month,
       revenue,
       ROUND(AVG(revenue) OVER (ORDER BY m
                ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0) AS revenue_ma3
FROM monthly
ORDER BY m;

-- ----------------------------------------------------------------------------
-- 3. YEARLY REVENUE + YoY GROWTH (LAG)
-- ----------------------------------------------------------------------------
WITH yearly AS (
    SELECT EXTRACT(YEAR FROM o.order_date)::int AS yr,
           ROUND(SUM(i.net_revenue), 2)        AS revenue
    FROM orders o
    JOIN order_items i USING (order_id)
    WHERE o.is_revenue
    GROUP BY 1
)
SELECT yr,
       revenue,
       LAG(revenue) OVER (ORDER BY yr) AS prev_year_revenue,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY yr))
                    / LAG(revenue) OVER (ORDER BY yr), 1) AS yoy_growth_pct
FROM yearly
ORDER BY yr;

-- ----------------------------------------------------------------------------
-- 4. MONTH-OVER-MONTH REVENUE GROWTH (LAG) — strong/weak periods
-- ----------------------------------------------------------------------------
WITH monthly AS (
    SELECT date_trunc('month', o.order_date) AS m,
           ROUND(SUM(i.net_revenue), 2)      AS revenue
    FROM orders o
    JOIN order_items i USING (order_id)
    WHERE o.is_revenue
    GROUP BY 1
)
SELECT to_char(m, 'YYYY-MM') AS month,
       revenue,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY m))
                    / LAG(revenue) OVER (ORDER BY m), 1) AS mom_growth_pct
FROM monthly
ORDER BY m;

-- ----------------------------------------------------------------------------
-- 5. REVENUE BY CATEGORY (with share — SUM OVER)
-- ----------------------------------------------------------------------------
SELECT p.category,
       ROUND(SUM(i.net_revenue), 2) AS revenue,
       SUM(i.quantity)               AS units_sold,
       ROUND(100.0 * SUM(i.net_revenue) / SUM(SUM(i.net_revenue)) OVER (), 1)
                                     AS revenue_share_pct
FROM order_items i
JOIN orders o   USING (order_id)
JOIN products p USING (product_id)
WHERE o.is_revenue
GROUP BY p.category
ORDER BY revenue DESC;

-- ----------------------------------------------------------------------------
-- 6. REVENUE BY COUNTRY (with rank and share)
-- ----------------------------------------------------------------------------
SELECT c.country,
       ROUND(SUM(i.net_revenue), 2) AS revenue,
       COUNT(DISTINCT o.customer_id) AS customers,
       RANK() OVER (ORDER BY SUM(i.net_revenue) DESC) AS country_rank,
       ROUND(100.0 * SUM(i.net_revenue) / SUM(SUM(i.net_revenue)) OVER (), 1)
                                     AS revenue_share_pct
FROM order_items i
JOIN orders o    USING (order_id)
JOIN customers c USING (customer_id)
WHERE o.is_revenue
GROUP BY c.country
ORDER BY revenue DESC;

-- ----------------------------------------------------------------------------
-- 7. REVENUE BY CUSTOMER SEGMENT (CASE is not needed — segment is a column,
--    but the pattern is shown for completeness via a derived grouping)
-- ----------------------------------------------------------------------------
SELECT c.customer_segment,
       COUNT(DISTINCT c.customer_id)  AS customers,
       ROUND(SUM(i.net_revenue), 2)   AS revenue,
       ROUND(SUM(i.net_revenue) / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2)
                                       AS revenue_per_customer
FROM order_items i
JOIN orders o    USING (order_id)
JOIN customers c USING (customer_id)
WHERE o.is_revenue
GROUP BY c.customer_segment
ORDER BY revenue DESC;

-- ============================================================================
-- ORDER ANALYTICS
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 8. ORDER STATUS DISTRIBUTION (CASE for grouping states)
-- ----------------------------------------------------------------------------
SELECT CASE
           WHEN order_status = 'Delivered'  THEN 'Delivered'
           WHEN order_status IN ('Shipped','Processing') THEN 'In-flight'
           WHEN order_status = 'Cancelled'  THEN 'Cancelled'
           WHEN order_status = 'Returned'   THEN 'Returned'
       END                              AS status_group,
       COUNT(*)                         AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM orders
GROUP BY 1
ORDER BY orders DESC;

-- ----------------------------------------------------------------------------
-- 9. ORDER KPIs: total / delivered / cancelled / returned (+ rates)
-- ----------------------------------------------------------------------------
SELECT COUNT(*)                                                        AS total_orders,
       COUNT(*) FILTER (WHERE order_status = 'Delivered')              AS delivered,
       COUNT(*) FILTER (WHERE order_status = 'Cancelled')              AS cancelled,
       COUNT(*) FILTER (WHERE order_status = 'Returned')               AS returned,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_status = 'Cancelled')
                    / COUNT(*), 1)                                     AS cancel_rate_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_status = 'Returned')
                    / COUNT(*), 1)                                     AS return_rate_pct
FROM orders;

-- ----------------------------------------------------------------------------
-- 10. PAYMENT METHOD DISTRIBUTION
-- ----------------------------------------------------------------------------
SELECT payment_method,
       COUNT(*)                              AS orders,
       ROUND(SUM(o.order_value), 2)          AS gross_value,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM orders o
GROUP BY payment_method
ORDER BY orders DESC;
