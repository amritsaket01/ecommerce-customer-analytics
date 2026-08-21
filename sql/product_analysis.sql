-- ============================================================================
-- product_analysis.sql — Product & category analytics
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. TOP 10 PRODUCTS BY REVENUE (RANK) + contribution (SUM OVER)
-- ----------------------------------------------------------------------------
WITH prod AS (
    SELECT p.product_id, p.product_name, p.category,
           SUM(i.net_revenue) AS revenue,
           SUM(i.quantity)    AS units
    FROM order_items i
    JOIN orders o   USING (order_id)
    JOIN products p USING (product_id)
    WHERE o.is_revenue
    GROUP BY p.product_id, p.product_name, p.category
)
SELECT product_id, product_name, category,
       ROUND(revenue, 2)                                                       AS revenue,
       units,
       RANK() OVER (ORDER BY revenue DESC)                                     AS revenue_rank,
       ROUND(100.0 * revenue / SUM(revenue) OVER (), 2)                        AS share_pct,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC)
                    / SUM(revenue) OVER (), 1)                                 AS cum_share_pct
FROM prod
ORDER BY revenue DESC
LIMIT 10;

-- ----------------------------------------------------------------------------
-- 2. TOP 10 PRODUCTS BY QUANTITY (units sold)
-- ----------------------------------------------------------------------------
SELECT p.product_id, p.product_name, p.category,
       SUM(i.quantity)                       AS units_sold,
       ROUND(SUM(i.net_revenue), 2)          AS revenue
FROM order_items i
JOIN orders o   USING (order_id)
JOIN products p USING (product_id)
WHERE o.is_revenue
GROUP BY p.product_id, p.product_name, p.category
ORDER BY units_sold DESC
LIMIT 10;

-- ----------------------------------------------------------------------------
-- 3. BOTTOM 10 PRODUCTS (lowest revenue — includes never-sold products)
--    LEFT JOIN so products with zero sales appear. A filtered `revenue_items`
--    CTE is used so non-revenue (cancelled/returned) lines are EXCLUDED, not
--    merely "un-joined" (which would silently keep their amounts).
-- ----------------------------------------------------------------------------
WITH revenue_items AS (
    SELECT i.*
    FROM order_items i
    JOIN orders o USING (order_id)
    WHERE o.is_revenue
)
SELECT p.product_id, p.product_name, p.category,
       COALESCE(ROUND(SUM(ri.net_revenue), 2), 0) AS revenue,
       COALESCE(SUM(ri.quantity), 0)              AS units_sold
FROM products p
LEFT JOIN revenue_items ri ON ri.product_id = p.product_id
GROUP BY p.product_id, p.product_name, p.category
ORDER BY revenue ASC, units_sold ASC
LIMIT 10;

-- ----------------------------------------------------------------------------
-- 4. CATEGORY PERFORMANCE (revenue + units + avg price + products)
-- ----------------------------------------------------------------------------
WITH revenue_items AS (
    SELECT i.*
    FROM order_items i
    JOIN orders o USING (order_id)
    WHERE o.is_revenue
)
SELECT p.category,
       COUNT(DISTINCT p.product_id)                     AS products,
       COUNT(DISTINCT ri.transaction_id)                AS transactions,
       COALESCE(SUM(ri.quantity), 0)                    AS units_sold,
       COALESCE(ROUND(SUM(ri.net_revenue), 2), 0)       AS revenue,
       COALESCE(ROUND(AVG(ri.unit_price), 2), 0)        AS avg_unit_price,
       ROUND(100.0 * COALESCE(SUM(ri.net_revenue), 0)
                   / SUM(COALESCE(SUM(ri.net_revenue), 0)) OVER (), 1)
                                                        AS revenue_share_pct
FROM products p
LEFT JOIN revenue_items ri ON ri.product_id = p.product_id
GROUP BY p.category
ORDER BY revenue DESC;

-- ----------------------------------------------------------------------------
-- 5. PRODUCT CONCENTRATION — how many products drive 80% of revenue?
-- ----------------------------------------------------------------------------
WITH prod AS (
    SELECT p.product_id,
           SUM(i.net_revenue) AS revenue
    FROM order_items i
    JOIN orders o   USING (order_id)
    JOIN products p USING (product_id)
    WHERE o.is_revenue
    GROUP BY p.product_id
),
ranked AS (
    SELECT product_id, revenue,
           SUM(revenue) OVER (ORDER BY revenue DESC) AS running_rev,
           SUM(revenue) OVER ()                      AS total_rev
    FROM prod
)
SELECT COUNT(*)                                   AS products_for_80pct,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM prod), 1)
                                                  AS pct_of_catalog
FROM ranked
WHERE running_rev <= 0.8 * total_rev;

-- ----------------------------------------------------------------------------
-- 6. QUANTITY vs REVENUE RELATIONSHIP BY CATEGORY
--    (reveals "high-volume cheap" vs "low-volume expensive" categories)
-- ----------------------------------------------------------------------------
SELECT p.category,
       ROUND(SUM(i.quantity), 0)                 AS units,
       ROUND(SUM(i.net_revenue), 0)              AS revenue,
       ROUND(SUM(i.net_revenue) / NULLIF(SUM(i.quantity), 0), 2)
                                                 AS revenue_per_unit
FROM order_items i
JOIN orders o   USING (order_id)
JOIN products p USING (product_id)
WHERE o.is_revenue
GROUP BY p.category
ORDER BY revenue DESC;
