# Power BI Dashboard — Design Blueprint

**Project:** E-Commerce Customer Intelligence & Revenue Analytics Platform
**Stage:** 8 — Power BI Dashboard (4 pages)

> This blueprint is a complete, build-ready specification. The underlying data
> is exported to `powerbi/data/` — import that folder and implement the pages
> below. All KPI values shown are the **real** numbers from this analysis.

---

## 0. Data model (load `powerbi/data/` in this order)

| Table | Type | Key | Notes |
|---|---|---|---|
| `customers.csv` | Dimension | `customer_id` | country, segment, signup_date, order_count |
| `products.csv` | Dimension | `product_id` | name, category, brand, unit_price |
| `orders.csv` | Fact (order) | `order_id` | customer_id FK, date, status, payment, is_revenue, order_value |
| `order_items.csv` | Fact (line) | `transaction_id` | order_id FK, product_id FK, qty, price, discount, net_revenue |
| `rfm_scored.csv` | Dimension | `customer_id` | R/F/M scores + segment (relate to customers) |
| `cohort_retention_long.csv` | Analytic | — | cohort × month_index × retention% (no relationship needed) |
| `monthly_kpis.csv` | Analytic | `month` | pre-aggregated monthly summary (optional convenience) |

### Relationships (star schema)
```
customers 1 ────< orders 1 ────< order_items >──── 1 products
rfm_scored 1 ─── 1 customers        (1:1 on customer_id)
```
Set **single-direction** filters (dimensions → facts). Do **not** create
bidirectional relationships — they cause ambiguity and slow the model.

### Calculated table (recommended)
A small **date table** for time intelligence (month/year/quarter/weekday):
```dax
Date = CALENDAR(DATE(2024,1,1), DATE(2025,12,31))
```
Add columns: `Year`, `Month Name`, `Quarter`, `YearMonth` (format "YYYY-MM").
Relate `Date[Date]` → `orders[order_date]`.

---

## 1. Core DAX measures (create once, reuse everywhere)

```dax
// ---- Revenue ----
Net Revenue = SUM(order_items[net_revenue])

Gross Sales = SUM(order_items[gross_sales])

Discount Amount = SUM(order_items[discount_amount])

// ---- Orders / Customers ----
Revenue Orders = CALCULATE(DISTINCTCOUNT(orders[order_id]), orders[is_revenue] = TRUE())

Total Orders = DISTINCTCOUNT(orders[order_id])

Total Customers = DISTINCTCOUNT(customers[customer_id])

Active Customers = CALCULATE(DISTINCTCOUNT(customers[customer_id]),
                            customers[order_count] > 0)

Repeat Customers = CALCULATE(DISTINCTCOUNT(customers[customer_id]),
                             customers[order_count] > 1)

// ---- KPIs ----
Avg Order Value = DIVIDE([Net Revenue], [Revenue Orders])

Repeat Customer Rate = DIVIDE([Repeat Customers], [Active Customers])

Avg Customer Value = DIVIDE([Net Revenue], [Active Customers])

// ---- Growth ----
Revenue PY =
    CALCULATE([Net Revenue],
              SAMEPERIODLASTYEAR('Date'[Date]))

YoY Growth % = DIVIDE([Net Revenue] - [Revenue PY], [Revenue PY])

// ---- Unit economics ----
Units Sold = SUM(order_items[quantity])
Revenue per Unit = DIVIDE([Net Revenue], [Units Sold])
```

> **Why `is_revenue = TRUE()` and not a page filter?** Cancelled/returned orders
> must stay in the model for *operational* visuals (status distribution, return
> rate). Revenue measures apply the filter themselves, so one model serves both.

---

## 2. Page 1 — Executive Overview

**KPI cards (top row):**

| KPI | Measure | Value |
|---|---|---|
| Total Revenue | `Net Revenue` | **$3.46M** |
| Total Orders | `Revenue Orders` | **11,436** |
| Total Customers | `Active Customers` | **4,503** |
| Avg Order Value | `Avg Order Value` | **$301.22** |
| Repeat Customer Rate | `Repeat Customer Rate` | **58.6%** |

**Visuals:**
1. **Line chart** — `Net Revenue` by `Date[Month]` → the Q4 spike, Q1 trough.
2. **Bar chart** — `Net Revenue` by `products[category]` → Electronics ≈ 46%.
3. **Top 10 table** — product, `Net Revenue`, `Units Sold` (ranked by revenue).
4. **Bar/Map** — `Net Revenue` by `customers[country]` → US ≈ 33%.
5. **Donut** — orders by `order_status` (with a note: revenue excludes Cancelled/Returned).

**Design:** 4 KPI cards left-aligned, trend chart centre, category + country on
right. One accent colour for KPIs; greys for everything else.

---

## 3. Page 2 — Customer Intelligence

**KPI cards:** Active Customers (4,503) · Repeat Customers (2,640) · Avg Customer Value ($833.82)

**Visuals:**
1. **Bar** — customers by `rfm_scored[segment]` (order: Champions → Lost).
2. **Bar** — `Net Revenue` by RFM segment (Champions = 45%).
3. **Histogram** — customer spending distribution (log axis; note mean vs median).
4. **Line** — new vs returning customers per month (two-series).
5. **Table** — top 10 customers (customer_id, country, segment, revenue).

**Design:** segment charts dominate; top-customer table bottom-right.

---

## 4. Page 3 — Product & Sales Analytics

**Visuals:**
1. **Top 10** products by `Net Revenue` (bar).
2. **Bottom 10** products by `Net Revenue` (bar, or flag for clearance).
3. **Bar** — `Net Revenue` by category.
4. **Bar** — `Units Sold` by category (compare vs revenue → high-ticket vs high-volume).
5. **Scatter** — units (x) vs revenue (y) per product, coloured by category.
6. **Line** — monthly `Net Revenue` + `YoY Growth %`.

**Design:** two-column layout; the scatter is the analytical centrepiece.

---

## 5. Page 4 — Customer Retention

**Visuals:**
1. **Matrix heatmap** — `cohort_retention_long`: rows = cohort, columns = month_index,
   values = `AVERAGE(retention_pct)`; conditional colour (0% → 100%).
2. **Line** — pooled retention curve (avg retention by month_index).
3. **Bar** — cohort size (new customers per month) → acquisition trend.
4. **Bar/table** — "at-risk" RFM segments (Cannot Lose Them, At Risk, Hibernating)
   with customer counts.

**Design:** heatmap top-left (largest), curves bottom; annotate the month-1 drop.

---

## 6. Design rules (professional, non-cluttered)

- **≤ 2 accent colours**; everything else neutral grey. No rainbow palettes.
- **No 3D charts, no gauge overload.** Every visual must answer a question.
- **Consistent fonts & number formats** ($, K/M, %).
- **One message per chart** — use titles as conclusions ("Champions drive 45% of revenue").
- **KPI cards** use a single large number + delta vs prior period where relevant.
- **Tooltips** on dense charts (heatmap, scatter) instead of cluttering labels.

---

## 7. Build order (15–20 min after import)

1. Import `powerbi/data/` → verify relationships auto-detect on keys.
2. Create the `Date` table + relationship.
3. Add the DAX measures (Section 1).
4. Build Page 1 → Page 2 → Page 3 → Page 4 using the specs above.
5. Set a consistent theme (View → Themes).

---

## 8. Numbers recap (for cross-checking your dashboard)

| Metric | Value |
|---|---|
| Net Revenue | $3,456,204 |
| Revenue orders | 11,436 |
| AOV | $301.22 |
| Registered customers | 8,000 |
| Active (≥1 order) | 4,503 (56.3%) |
| Repeat (>1 order) | 2,640 (58.6% of active) |
| Champions | 605 customers, 45.0% of revenue |
| Cannot Lose Them | 344 customers, 11.6% of revenue, ~417 days dormant |
| Top country | United States, 33.2% |
| Top category | Electronics, 46.4% |
| Month-1 retention | ~13–14% |
