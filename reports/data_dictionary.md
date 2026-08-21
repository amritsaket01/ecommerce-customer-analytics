# Data Dictionary — E-Commerce Customer Analytics

> **Project:** E-Commerce Customer Intelligence & Revenue Analytics Platform
> **Stage:** 1 — Data Understanding (produced BEFORE any cleaning)
> **Source:** `data/raw/*.csv` — synthetic dataset (`src/generate_data.py`, seed = 42)

This dictionary documents every column in the four raw files: its type, meaning,
business purpose, and the data-quality issues observed during profiling.

| File | Role in model | Rows | Granularity |
|---|---|---|---|
| `ecommerce_transactions.csv` | **Fact** | ~32.9k | one row per product sold (line item) |
| `orders.csv` | **Fact** | 14.0k | one row per order (header) |
| `customers.csv` | **Dimension** | ~8.0k | one row per customer |
| `products.csv` | **Dimension** | ~500 | one row per product |

---

## 1. `ecommerce_transactions.csv` — Fact (line items)

| Column | Type | Description | Business Purpose | Known Issues (from profiling) |
|---|---|---|---|---|
| `transaction_id` | string | Unique line-item identifier | Primary key; audit trail of every item sold | 958 duplicated keys (double-entry) |
| `order_id` | string | FK → `orders.order_id` | Groups line items into an order | 31 orphans (order doesn't exist) |
| `product_id` | string | FK → `products.product_id` | Identifies the product sold | 33 orphans (product doesn't exist) |
| `quantity` | integer → object | Units of the product purchased | Drives gross sales & stock/replenishment | Free-text values (`N/A`, `two`, `2x`); 159 rows ≤ 0 |
| `unit_price` | float | Price per unit at time of sale | Base of revenue calculation | 91 rows ≤ 0; 3,272 statistical outliers |
| `discount` | float (0–1) | Discount rate applied to the line | Derives discount amount & net revenue | 659 missing (2%); stored as rate not currency |

**Derived fields (created in cleaning, not present in raw):**
`gross_sales = quantity × unit_price`, `discount_amount = gross_sales × discount`,
`net_revenue = gross_sales − discount_amount`.

---

## 2. `orders.csv` — Fact (order header)

| Column | Type | Description | Business Purpose | Known Issues |
|---|---|---|---|---|
| `order_id` | string | Unique order identifier | Primary key; joins to line items | none |
| `customer_id` | string | FK → `customers.customer_id` | Attribute orders to customers | none found |
| `order_date` | string → date | Date the order was placed | Time-series revenue & cohort analysis | Stored as string; 153 outside 2024–25 window (63 future) |
| `payment_method` | string | How the customer paid | Channel/payment mix reporting | 134 missing; lowercase duplicates (`paypal` vs `PayPal`) |
| `order_status` | string | Fulfilment state of the order | Fulfilment health; excludes cancelled/returned from net revenue | lowercase duplicates (`delivered` vs `Delivered`) |
| `shipping_cost` | float | Delivery charge on the order | Cost-to-serve & margin analysis | none |

---

## 3. `customers.csv` — Dimension (customers)

| Column | Type | Description | Business Purpose | Known Issues |
|---|---|---|---|---|
| `customer_id` | string | Unique customer identifier | Primary key; joins to orders | 3 duplicated keys |
| `country` | string | Customer's country | Geographic segmentation & reporting | 80 missing; aliases (`USA`, `U.K.`, `united states`) |
| `customer_segment` | string | Market segment | B2C vs B2B-style analysis | 75 missing; values: `Consumer`, `Corporate`, `Home Office` |
| `signup_date` | string → date | Date the account was created | New-customer & cohort definition | Stored as string; spans 2022 → mid-2025 |

> **Note:** ~4,500 of ~8,000 customers have placed at least one order; the rest are
> registered-but-inactive — a meaningful target for activation & churn analysis.

---

## 4. `products.csv` — Dimension (products)

| Column | Type | Description | Business Purpose | Known Issues |
|---|---|---|---|---|
| `product_id` | string | Unique product identifier | Primary key; joins to line items | 3 duplicated keys |
| `product_name` | string | Display name of the product | Readability in reports | some names repeat across products |
| `category` | string | Product category (8 groups) | Category performance analysis | 2 missing; lowercase duplicates (`grocery` vs `Grocery`) |
| `brand` | string | Brand/manufacturer | Brand-level contribution analysis | 2 missing |
| `unit_price` | float | List price of the product | Price band & margin analysis | 50 statistical outliers (data-entry errors) |

---

## Relationships (star schema)

```
        products (dim)                customers (dim)
             │ 1                            │ 1
             │                              │
             ▼                              ▼
 ecommerce_transactions (fact)   ──   orders (fact)
   order_id ─────────────────────► order_id (1 order : N line items)
   product_id ──► products.product_id
                            orders.customer_id ──► customers.customer_id
```

- `orders` and `ecommerce_transactions` are both **facts** (they record events with measures).
- `customers` and `products` are **dimensions** (they describe the "who" and "what").
- The natural key relationships are: transactions→orders (many-to-one), transactions→products (many-to-one), orders→customers (many-to-one).

---

## Post-cleaning schema (Stage 2)

Cleaned tables are written to `data/processed/`. Key changes from raw:

| Table | Rows (raw → clean) | Changes applied |
|---|---|---|
| `products.csv` | 503 → 500 | 3 duplicate `product_id`s dropped; missing `category`/`brand` → `"Unknown"`; category case normalised; 5 price errors corrected to category median |
| `customers.csv` | 8,003 → 8,000 | 3 duplicates dropped; missing `country`/`segment` → `"Unknown"`; country aliases canonicalised; `signup_date` → datetime |
| `orders.csv` | 14,000 → 13,847 | 153 out-of-window orders dropped; missing `payment_method` → `"Unknown"`; casing normalised; `order_date` → datetime; added `is_revenue` + `order_value` |
| `ecommerce_transactions.csv` | 32,894 → 31,268 | 958 duplicates, 64 orphans, 250 invalid-quantity and 91 invalid-price rows dropped; quantity parsed; `unit_price` re-synced from catalog; added `gross_sales`, `discount_amount`, `net_revenue` |

**New columns introduced in Stage 2:**

| Column | Table | Type | Meaning |
|---|---|---|---|
| `is_revenue` | orders | bool | `False` for `Cancelled`/`Returned` (kept for ops analysis, excluded from revenue KPIs) |
| `order_value` | orders | float | Σ `net_revenue` of the order's line items (merchandise value, ex-shipping) |
| `gross_sales` | transactions | float | `quantity × unit_price` |
| `discount_amount` | transactions | float | `gross_sales × discount` |
| `net_revenue` | transactions | float | `gross_sales − discount_amount` |
| `order_count` | customers | int | number of orders placed (all statuses) |

**Recoding notes:** `discount` is stored as a **rate** (0–1). `"Unknown"` is used
as the explicit missing-category label. Country values are canonicalised to full
names (`United States`, `United Kingdom`, …).
