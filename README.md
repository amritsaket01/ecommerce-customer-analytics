# E-Commerce Customer Intelligence & Revenue Analytics Platform

**End-to-end data analytics project** that transforms raw e-commerce transaction
data into a clean analytical database, business insights, customer segmentation
(RFM + cohort), and an interactive Power BI dashboard.

Built with **Python · Pandas · SQL (PostgreSQL) · Matplotlib/Seaborn · Power BI**
and an optional **scikit-learn** churn model.

---

## 1. Project Overview

A retail e-commerce business generates ~30,000 transactions across ~8,000
customers and ~500 products over two years. This project takes that raw, messy
data through a complete analytics pipeline — **profiling → cleaning → database
modelling → SQL analytics → EDA → customer segmentation → dashboarding → ML** —
to answer the core business questions: *who are our most valuable customers,
what drives revenue, who is at risk of churning, and what should we do about it?*

## 2. Business Problem

The business lacked a single source of truth: revenue was overstated by
cancelled/returned orders, customer data was inconsistent (aliases, missing
fields), and there was no segmentation to guide marketing spend. The goal was to
turn raw operational data into **actionable customer intelligence** — not just a
dashboard, but a decision framework for retention and growth.

## 3. Objectives

1. Build a **clean, validated analytical database** from raw files.
2. Measure **revenue, customer, product and order KPIs** with SQL.
3. Segment customers with **RFM** and track **retention via cohorts**.
4. Surface everything in a **4-page Power BI dashboard** (plus a live mock).
5. Optionally **predict churn** and prioritise retention.
6. Deliver **specific, analysis-backed business recommendations**.

## 4. Dataset

Synthetic but realistic dataset (`src/generate_data.py`, fixed seed = 42 for full
reproducibility). It intentionally contains the data-quality issues a real source
system would have — missing values, duplicates, invalid quantities/prices,
inconsistent categoricals, outliers, orphan keys, cancelled/returned orders.

| File | Role | Rows (raw → clean) |
|---|---|---|
| `ecommerce_transactions.csv` | Fact — line items | 32,894 → 31,268 |
| `orders.csv` | Fact — order headers | 14,000 → 13,847 |
| `customers.csv` | Dimension — customers | 8,003 → 8,000 |
| `products.csv` | Dimension — products | 503 → 500 |

Full field-level documentation: [`reports/data_dictionary.md`](reports/data_dictionary.md).

## 5. Architecture

```
Raw Dataset
   │
   ▼
Data Profiling          (notebooks/01) — understand before touching
   │
   ▼
Data Cleaning           (src/data_cleaning.py) — validated, no silent deletes
   │
   ▼
PostgreSQL Database     (sql/schema.sql) — star schema, FKs, checks
   │
   ├── SQL Analytics    (sql/*.sql) — KPIs, growth, segmentation
   ├── Python EDA       (notebooks/03) — 13 annotated charts
   │
   ├── Customer Intelligence
   │      ├── RFM       (src/rfm_analysis.py, notebooks/04)
   │      └── Cohorts   (notebooks/05, sql/cohort_analysis.sql)
   │
   ▼
Power BI Dashboard      (powerbi/ blueprint + live mock)
   │
   ▼
Business Insights       (reports/business_insights.md)
   │
   └── Optional ML      (notebooks/06 — churn prediction)
```

## 6. Technology Stack

| Layer | Technology | Why |
|---|---|---|
| Data processing | Python, Pandas, NumPy | standard, readable, reproducible |
| Database | PostgreSQL | relational integrity (FKs), window functions |
| Analytics | SQL | set-based, auditable, performant |
| Visualisation | Matplotlib, Seaborn | Python-native EDA charts |
| BI | Power BI (blueprint) + live HTML mock | interactive business-facing layer |
| ML (optional) | scikit-learn | Logistic Regression + Random Forest |

## 7. Data Cleaning

Every transformation is documented with the **Problem → Business Impact →
Solution → Reason** framework (see `notebooks/02_data_cleaning.ipynb`). Highlights:

- **Duplicates** (958 line items, 3+3 dim rows) → deduped.
- **Missing values** → `"Unknown"` (honest) rather than mode-imputation (biasing).
- **Price errors** → fixed with a *category-aware* threshold (>10× category median),
  not blind IQR winsorization (which over-flagged 45 legitimate high-value items).
- **Cancelled/returned orders** → *flagged* (`is_revenue`), not deleted, preserving
  operational history.
- **Orphan foreign keys** → resolved against cleaned dimensions.
- **Derived fields** → `gross_sales`, `discount_amount`, `net_revenue`,
  `order_value`, `order_count`.

## 8. Database Design

Star schema (`sql/schema.sql`):

```
customers 1 ──< orders 1 ──< order_items >── 1 products
   (dim)          (fact)        (fact)          (dim)
```

- Two fact tables at **different grains** (order vs line-item).
- `NUMERIC` for money (exact), `TEXT` + `CHECK` for categoricals (flexible).
- `is_revenue` flag + precomputed `order_value` for fast, correct KPIs.
- `sql/data_quality.sql` — 7 post-load checks, all passing (0 duplicates, 0 orphans,
  0 money mismatches).

## 9. SQL Analytics

`sql/revenue_analysis.sql`, `customer_analysis.sql`, `product_analysis.sql`,
`cohort_analysis.sql` — 22+ queries using JOINs, CTEs, `CASE`, window functions
(`LAG`, `RANK`, `ROW_NUMBER`, `NTILE`, `SUM OVER`, `AVG OVER`), `FILTER`,
`PERCENTILE_CONT`.

## 10. EDA

`notebooks/03_eda.ipynb` — 13 charts across revenue, customers, products,
geography, each annotated (what → pattern → why it matters → decision).

## 11. RFM Analysis

`src/rfm_analysis.py` + `notebooks/04_rfm_analysis.ipynb` — Recency/Frequency/
Monetary scored 1–5 and mapped to 8 segments (Champions, Loyal, Potential
Loyalists, New, Cannot Lose Them, At Risk, Lost, Hibernating). Key design
decision: **fixed buckets for Frequency** (not quintiles) because 45% of
customers have exactly one order — documented in the module docstring.

## 12. Cohort Analysis

`notebooks/05_cohort_analysis.ipynb` + `sql/cohort_analysis.sql` — retention by
first-purchase month, retention % heatmap, pooled retention curve, cohort size
trend. Python and SQL implementations cross-validated to identical results.

## 13. Power BI Dashboard

- `powerbi/dashboard_blueprint.md` — complete 4-page spec with DAX measures,
  data model, relationships and design rules.
- `powerbi/dashboard/` — **live interactive dashboard** (self-contained HTML +
  vendored Chart.js) mirroring the Power BI design, with the real data.
- `powerbi/data/` — analysis-ready CSVs for import into Power BI Desktop.

## 14. Key Business Insights

Full detail in [`reports/business_insights.md`](reports/business_insights.md):

- **Revenue $3.46M**, +18.6% YoY, with strong Q4 seasonality.
- **Electronics = 46%** of revenue; **US = 33%**; **top 20% customers = 64%**.
- **Champions (15% of customers) = 45% of revenue**; Cannot Lose Them (344)
  hold 12% of revenue but are ~417 days dormant.
- **44% of registered customers never ordered**; month-1 retention collapses to
  ~13% — the single biggest churn point.
- **New-customer acquisition declined through 2025** — retention is now the
  growth lever.

## 15. Business Recommendations

Seven specific actions, e.g.: protect the top-10 Electronics SKUs (a stockout on
the #1 product ≈ 5% revenue risk); launch a second-purchase incentive 2–3 weeks
after first order; targeted win-back on "Cannot Lose Them"; re-activate the
dormant base; localise pricing by market AOV.

## 16. Optional ML — Churn Prediction

`notebooks/06_churn_prediction.ipynb` — Logistic Regression (AUC 0.75) and Random
Forest, with a documented **leakage decision** (recency excluded from features).
Output is a churn-probability score layered onto RFM value for prioritised
retention.

## 17. Project Structure

```
ecommerce-customer-analytics/
├── data/
│   ├── raw/                       # source CSVs (generated, seed=42)
│   └── processed/                 # cleaned + enriched outputs
├── notebooks/
│   ├── 01_data_profiling.ipynb
│   ├── 02_data_cleaning.ipynb
│   ├── 03_eda.ipynb
│   ├── 04_rfm_analysis.ipynb
│   ├── 05_cohort_analysis.ipynb
│   └── 06_churn_prediction.ipynb
├── sql/
│   ├── schema.sql
│   ├── data_quality.sql
│   ├── revenue_analysis.sql
│   ├── customer_analysis.sql
│   ├── product_analysis.sql
│   └── cohort_analysis.sql
├── src/
│   ├── generate_data.py
│   ├── data_cleaning.py
│   ├── feature_engineering.py
│   ├── rfm_analysis.py
│   ├── load_db.py
│   ├── export_powerbi.py
│   ├── gen_dashboard.py
│   └── utils.py
├── powerbi/
│   ├── dashboard_blueprint.md
│   ├── dashboard/                 # live interactive mock
│   └── data/                      # Power BI import tables
├── reports/
│   ├── data_dictionary.md
│   └── business_insights.md
├── requirements.txt
└── README.md
```

## 18. How to Run

```bash
# 1. install
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. (re)generate the raw dataset  [fixed seed => identical output]
python -m src.generate_data        # or: python src/generate_data.py

# 3. clean the data
python -m src.data_cleaning

# 4. load into PostgreSQL (needs a running Postgres)
python -m src.load_db
psql -h localhost -U analyst -d ecommerce -f sql/data_quality.sql

# 5. run the notebooks
jupyter notebook notebooks/

# 6. export Power BI data + rebuild the live dashboard
python -m src.export_powerbi
python -m src.gen_dashboard
python -m http.server 8000 --directory powerbi/dashboard   # -> localhost:8000
```

## 19. Future Improvements

- Replace the synthetic dataset with real production data (and a data dictionary
  signed off by the business).
- Add a **date dimension** if fiscal calendars/holidays become relevant.
- Automate the pipeline (a scheduler / dbt-style transforms) and add incremental
  loads.
- Extend the churn model with product-category affinities and time-based features
  (excluding recency) — and calibrate the probability threshold to the cost of a
  false positive vs a missed churner.
- Move the dashboard from the HTML mock to a production Power BI report on top of
  the live database.
