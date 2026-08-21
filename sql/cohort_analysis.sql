-- ============================================================================
-- cohort_analysis.sql — customer cohort retention (SQL version)
-- ============================================================================
-- Cohort = the month a customer made their FIRST purchase.
-- Retention = % of a cohort that placed an order K months later.
--
-- The Python notebook (notebooks/05_cohort_analysis.ipynb) does the same and
-- produces the heatmap; this SQL gives the identical matrix for those who
-- prefer the computation in the database.

-- ----------------------------------------------------------------------------
-- 1. Cohort retention matrix (long format: cohort, month_index, retained)
--    month_index 0 = acquisition month.
-- ----------------------------------------------------------------------------
WITH rev_orders AS (
    SELECT customer_id, order_date
    FROM orders
    WHERE is_revenue
),
first_purchase AS (
    SELECT customer_id,
           MIN(order_date)                                        AS first_date
    FROM rev_orders
    GROUP BY customer_id
),
cohort_months AS (
    SELECT ro.customer_id,
           date_trunc('month', fp.first_date)                     AS cohort,
           date_trunc('month', ro.order_date)                     AS order_month
    FROM rev_orders ro
    JOIN first_purchase fp USING (customer_id)
),
cohort_size AS (
    SELECT cohort, COUNT(DISTINCT customer_id) AS size
    FROM cohort_months
    GROUP BY cohort
),
retained AS (
    SELECT cohort,
           (EXTRACT(YEAR FROM order_month) * 12 + EXTRACT(MONTH FROM order_month))
         - (EXTRACT(YEAR FROM cohort)      * 12 + EXTRACT(MONTH FROM cohort))
           AS month_index,
           COUNT(DISTINCT customer_id) AS active
    FROM cohort_months
    GROUP BY cohort, month_index
)
SELECT to_char(r.cohort, 'YYYY-MM')                                AS cohort,
       r.month_index,
       r.active,
       cs.size                                                     AS cohort_size,
       ROUND(100.0 * r.active / cs.size, 1)                        AS retention_pct
FROM retained r
JOIN cohort_size cs USING (cohort)
ORDER BY cohort, month_index;

-- ----------------------------------------------------------------------------
-- 2. Pooled retention curve (average retention at each month of life)
-- ----------------------------------------------------------------------------
WITH rev_orders AS (
    SELECT customer_id, order_date FROM orders WHERE is_revenue
),
first_purchase AS (
    SELECT customer_id, MIN(order_date) AS first_date
    FROM rev_orders GROUP BY customer_id
),
cohort_months AS (
    SELECT ro.customer_id,
           date_trunc('month', fp.first_date) AS cohort,
           date_trunc('month', ro.order_date) AS order_month
    FROM rev_orders ro
    JOIN first_purchase fp USING (customer_id)
),
cohort_size AS (
    SELECT cohort, COUNT(DISTINCT customer_id) AS size
    FROM cohort_months GROUP BY cohort
),
retained AS (
    SELECT cohort,
           (EXTRACT(YEAR FROM order_month) * 12 + EXTRACT(MONTH FROM order_month))
         - (EXTRACT(YEAR FROM cohort)      * 12 + EXTRACT(MONTH FROM cohort))
           AS month_index,
           COUNT(DISTINCT customer_id) AS active
    FROM cohort_months
    GROUP BY cohort, month_index
)
SELECT month_index,
       ROUND(AVG(100.0 * active / size), 1) AS avg_retention_pct,
       COUNT(*)                             AS cohorts_observed
FROM retained r
JOIN cohort_size cs USING (cohort)
GROUP BY month_index
ORDER BY month_index;

-- ----------------------------------------------------------------------------
-- 3. Cohort size trend (new revenue customers per month)
-- ----------------------------------------------------------------------------
WITH first_purchase AS (
    SELECT customer_id, MIN(order_date) AS first_date
    FROM orders
    WHERE is_revenue
    GROUP BY customer_id
)
SELECT to_char(date_trunc('month', first_date), 'YYYY-MM') AS cohort,
       COUNT(*)                                            AS new_customers
FROM first_purchase
GROUP BY 1
ORDER BY 1;
