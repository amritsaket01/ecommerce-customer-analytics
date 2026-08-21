-- ============================================================================
-- schema.sql — E-Commerce Customer Intelligence & Revenue Analytics Platform
-- ============================================================================
-- PostgreSQL 17   |   Target: `ecommerce` database
--
-- DESIGN OVERVIEW
-- ---------------
-- A STAR SCHEMA (dimensional model) with two dimension tables and two fact
-- tables at different grains:
--
--   customers (dimension)            products (dimension)
--        │ 1                              │ 1
--        │                                │
--        ▼                                ▼
--   orders (fact — order grain)    order_items (fact — line-item grain)
--        │ 1
--        ▼
--   order_items (fact — line-item grain)
--
--   customers 1 ──< orders 1 ──< order_items >── 1 products
--   (a customer places many orders; an order has many line items; each line
--    item references one product)
--
-- WHY A STAR SCHEMA (and not 3NF)?
--   - Analytical/BI workloads mostly need "give me revenue by <dimension>".
--   - Fewer joins = faster, simpler, and easier to model in Power BI.
--   - Facts store measures + keys; dimensions store descriptive attributes.
--   - 3NF would minimise redundancy but multiply joins for every report.
--
-- WHY TWO FACT TABLES (orders AND order_items)?
--   - They are at different grains. `orders` holds order-level facts
--     (shipping cost, status, payment method); `order_items` holds line-level
--     facts (quantity, price, discount, revenue). Mixing grains in one table
--     forces repeating order attributes on every line (or vice versa).
--
-- WHY NUMERIC (not FLOAT/REAL) for money?
--   - FLOAT is binary and cannot represent decimal money exactly
--     (0.1 + 0.2 != 0.3). NUMERIC is exact — mandatory for financial sums.
--
-- WHY TEXT (not ENUM) for categorical columns?
--   - ENUM types require an ALTER TABLE to add/rename values and complicate
--     migrations. TEXT + CHECK constraints (where needed) give the same
--     integrity with more flexibility.
--
-- WHY NO separate date dimension?
--   - PostgreSQL's date functions (date_trunc, EXTRACT) cover year/month/
--     weekday analysis. A date dimension only pays off when you need fiscal
--     calendars or holiday flags — not the case here. (Avoid over-engineering.)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Teardown (idempotent re-run) — children before parents
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

-- ----------------------------------------------------------------------------
-- DIMENSION: customers
-- ----------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id      VARCHAR(20) PRIMARY KEY,
    country          TEXT        NOT NULL,
    customer_segment TEXT        NOT NULL,
    signup_date      DATE        NOT NULL,
    order_count      INTEGER     NOT NULL DEFAULT 0,

    CONSTRAINT chk_customers_order_count CHECK (order_count >= 0)
);

-- ----------------------------------------------------------------------------
-- DIMENSION: products
-- ----------------------------------------------------------------------------
CREATE TABLE products (
    product_id   VARCHAR(20)  PRIMARY KEY,
    product_name TEXT         NOT NULL,
    category     TEXT         NOT NULL,
    brand        TEXT         NOT NULL,
    unit_price   NUMERIC(10,2) NOT NULL,

    CONSTRAINT chk_products_price CHECK (unit_price >= 0)
);

-- ----------------------------------------------------------------------------
-- FACT: orders (order grain)
-- ----------------------------------------------------------------------------
CREATE TABLE orders (
    order_id       VARCHAR(20)   PRIMARY KEY,
    customer_id    VARCHAR(20)   NOT NULL REFERENCES customers(customer_id),
    order_date     DATE          NOT NULL,
    payment_method TEXT          NOT NULL,
    order_status   TEXT          NOT NULL,
    shipping_cost  NUMERIC(8,2)  NOT NULL DEFAULT 0,
    is_revenue     BOOLEAN       NOT NULL,   -- FALSE for Cancelled / Returned
    order_value    NUMERIC(12,2) NOT NULL DEFAULT 0,  -- sum of line net_revenue

    CONSTRAINT chk_orders_shipping CHECK (shipping_cost >= 0),
    CONSTRAINT chk_orders_value    CHECK (order_value >= 0)
);

-- ----------------------------------------------------------------------------
-- FACT: order_items (line-item grain)  — sourced from ecommerce_transactions
-- ----------------------------------------------------------------------------
CREATE TABLE order_items (
    transaction_id  VARCHAR(20)   PRIMARY KEY,   -- natural line-item key
    order_id        VARCHAR(20)   NOT NULL REFERENCES orders(order_id),
    product_id      VARCHAR(20)   NOT NULL REFERENCES products(product_id),
    quantity        INTEGER       NOT NULL,
    unit_price      NUMERIC(10,2) NOT NULL,
    discount        NUMERIC(4,2)  NOT NULL DEFAULT 0,  -- rate 0..1
    gross_sales     NUMERIC(12,2) NOT NULL,
    discount_amount NUMERIC(12,2) NOT NULL,
    net_revenue     NUMERIC(12,2) NOT NULL,

    CONSTRAINT chk_items_qty      CHECK (quantity > 0),
    CONSTRAINT chk_items_price    CHECK (unit_price >= 0),
    CONSTRAINT chk_items_discount CHECK (discount BETWEEN 0 AND 1)
);

-- ----------------------------------------------------------------------------
-- INDEXES — on foreign keys and the most-used filter/join columns
-- ----------------------------------------------------------------------------
CREATE INDEX idx_orders_customer     ON orders(customer_id);
CREATE INDEX idx_orders_date         ON orders(order_date);
CREATE INDEX idx_items_order         ON order_items(order_id);
CREATE INDEX idx_items_product       ON order_items(product_id);

-- ----------------------------------------------------------------------------
-- COMMENTS (self-documenting schema)
-- ----------------------------------------------------------------------------
COMMENT ON TABLE customers  IS 'Dimension: one row per registered customer.';
COMMENT ON TABLE products   IS 'Dimension: one row per product (catalog).';
COMMENT ON TABLE orders     IS 'Fact (order grain): one row per order header.';
COMMENT ON TABLE order_items IS 'Fact (line-item grain): one row per product sold within an order.';
COMMENT ON COLUMN orders.is_revenue IS 'FALSE for Cancelled/Returned orders — exclude from revenue KPIs.';
COMMENT ON COLUMN orders.order_value IS 'Merchandise value (sum of line net_revenue), excluding shipping.';
