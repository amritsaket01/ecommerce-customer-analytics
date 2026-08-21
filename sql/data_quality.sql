-- ============================================================================
-- data_quality.sql — post-load validation checks
-- ============================================================================
-- Run AFTER `python -m src.load_db`. Every query returns rows ONLY when a
-- problem exists (or a count that must match an expectation). If all checks
-- return 0 / empty, the load is clean.

-- ----------------------------------------------------------------------------
-- 1. Row counts vs. the cleaned CSVs (expect: customers 8000, products 500,
--    orders 13847, order_items 31268)
-- ----------------------------------------------------------------------------
SELECT 'customers'   AS tbl, COUNT(*) AS rows FROM customers
UNION ALL SELECT 'products',   COUNT(*) FROM products
UNION ALL SELECT 'orders',     COUNT(*) FROM orders
UNION ALL SELECT 'order_items', COUNT(*) FROM order_items;

-- ----------------------------------------------------------------------------
-- 2. Duplicate primary keys (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT 'customers' AS tbl, customer_id AS dup_key, COUNT(*) AS n
FROM customers GROUP BY customer_id HAVING COUNT(*) > 1
UNION ALL SELECT 'products', product_id, COUNT(*) FROM products GROUP BY product_id HAVING COUNT(*) > 1
UNION ALL SELECT 'orders', order_id, COUNT(*) FROM orders GROUP BY order_id HAVING COUNT(*) > 1
UNION ALL SELECT 'order_items', transaction_id, COUNT(*) FROM order_items GROUP BY transaction_id HAVING COUNT(*) > 1;

-- ----------------------------------------------------------------------------
-- 3. Orphan foreign keys — referential integrity (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS orphan_orders_customer
FROM orders o LEFT JOIN customers c USING (customer_id)
WHERE c.customer_id IS NULL;

SELECT COUNT(*) AS orphan_items_order
FROM order_items i LEFT JOIN orders o USING (order_id)
WHERE o.order_id IS NULL;

SELECT COUNT(*) AS orphan_items_product
FROM order_items i LEFT JOIN products p USING (product_id)
WHERE p.product_id IS NULL;

-- ----------------------------------------------------------------------------
-- 4. Business-rule violations (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS neg_qty          FROM order_items WHERE quantity <= 0;
SELECT COUNT(*) AS neg_price        FROM order_items WHERE unit_price < 0;
SELECT COUNT(*) AS bad_discount     FROM order_items WHERE discount < 0 OR discount > 1;
SELECT COUNT(*) AS neg_shipping     FROM orders WHERE shipping_cost < 0;
SELECT COUNT(*) AS out_of_window    FROM orders WHERE order_date NOT BETWEEN '2024-01-01' AND '2025-12-31';

-- ----------------------------------------------------------------------------
-- 5. Money reconciliation — derived fields must be internally consistent
--    (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS gross_mismatch
FROM order_items
WHERE gross_sales <> ROUND(quantity * unit_price, 2);

SELECT COUNT(*) AS net_mismatch
FROM order_items
WHERE net_revenue <> ROUND(gross_sales - discount_amount, 2);

-- ----------------------------------------------------------------------------
-- 6. Order-value consistency: orders.order_value must equal the sum of its
--    line items' net_revenue (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS order_value_mismatch
FROM orders o
JOIN (SELECT order_id, ROUND(SUM(net_revenue), 2) AS calc
      FROM order_items GROUP BY order_id) i USING (order_id)
WHERE o.order_value <> i.calc;

-- ----------------------------------------------------------------------------
-- 7. is_revenue flag consistency (must return 0 rows)
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS flag_mismatch
FROM orders
WHERE (order_status IN ('Cancelled', 'Returned') AND is_revenue)
   OR (order_status NOT IN ('Cancelled', 'Returned') AND NOT is_revenue);
