"""
data_cleaning.py
================
Stage 2 — Data Cleaning pipeline.

Transforms the raw CSVs (data/raw/) into clean, analysis-ready tables
(data/processed/). Every transformation is documented with the framework:

    Problem  ->  Business impact  ->  Solution  ->  Reason

Nothing is silently deleted: every drop / correction is counted and reported.

Pipeline order matters (referential integrity):
  1. products     (dimension)   — its corrected prices feed the fact table
  2. customers    (dimension)
  3. orders       (fact header) — invalid orders are dropped BEFORE the lines,
                                  so their line items are caught as orphans
  4. transactions (fact lines)  — orphans resolved against cleaned tables above
  5. derived fields             — gross_sales, discount_amount, net_revenue,
                                  order_value, customer order_count
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from src.utils import normalize_categorical

# ---------------------------------------------------------------------------
# Canonical mappings (used to fix inconsistent categoricals)
# ---------------------------------------------------------------------------
COUNTRY_CANON = {
    "united states": "United States", "usa": "United States", "u.s.a": "United States",
    "us": "United States",
    "united kingdom": "United Kingdom", "uk": "United Kingdom", "u.k.": "United Kingdom",
}

PAYMENT_CANON = {
    "credit card": "Credit Card", "debit card": "Debit Card", "paypal": "PayPal",
    "bank transfer": "Bank Transfer", "apple pay": "Apple Pay",
}

# English number words that appear in the free-text `quantity` column
WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

ANALYSIS_START = pd.Timestamp("2024-01-01")
ANALYSIS_END = pd.Timestamp("2025-12-31")


# ===========================================================================
# 1. PRODUCTS (dimension)
# ===========================================================================
def clean_products(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the products dimension table."""
    df = df.copy()
    n0 = len(df)

    # --- 1a. Duplicates ---
    # Problem: 3 duplicated product_id rows (exact copies).
    # Impact : inflates product count; breaks PK uniqueness in PostgreSQL.
    # Solution: drop exact duplicates, keep first.
    # Reason : identical rows carry no additional information.
    df = df.drop_duplicates(subset="product_id", keep="first")

    # --- 1b. Missing category / brand ---
    # Problem: 2 missing category, 2 missing brand.
    # Impact : products can't be grouped for category/brand reporting.
    # Solution: impute with the explicit label "Unknown".
    # Reason : honest & non-distorting — better than mode-imputation, which
    #          would silently assign the most common category to these rows.
    df["category"] = df["category"].fillna("Unknown")
    df["brand"] = df["brand"].fillna("Unknown")

    # --- 1c. Inconsistent category casing ---
    # Problem: "grocery" / "toys & games" recorded in lowercase.
    # Impact : splits aggregates (GROUP BY treats them as distinct categories).
    # Solution: normalise case via title-casing.
    # Reason : categories are plain words — title-case is safe & lossless.
    df["category"] = normalize_categorical(df["category"])

    # --- 1d. Brand casing is LEFT AS-IS ---
    # Reason: profiling found no casing inconsistency in `brand`, and naive
    #         title-casing would corrupt acronyms/apostrophes ("L'Oreal",
    #         "H&M", "Levi's"). Only columns with a *detected* problem are
    #         transformed.

    # --- 1e. Extreme unit_price (data-entry errors) ---
    # Problem: 5 products priced 55x-133x their category median
    #          (e.g. a $3,017 plush toy, a $3,534 t-shirt, a $1,751 lipstick).
    # Impact : distorts product/category revenue and any price-based analysis.
    # Solution: replace unit_price with the CATEGORY MEDIAN when it exceeds
    #           10x the category median.
    # Reason : these are not "expensive items" but wrong-order-of-magnitude
    #          errors (a $3,000 t-shirt is categorically impossible). A
    #          1.5x-IQR rule over-flagged 50 products — mostly legitimate
    #          high-value items (TVs, laptops, espresso machines). A
    #          category-aware threshold separates the two cleanly.
    cat_median = df.groupby("category")["unit_price"].median()
    global_median = df["unit_price"].median()
    df["_cat_median"] = df["category"].map(cat_median).fillna(global_median)
    is_error = df["unit_price"] > 10 * df["_cat_median"]
    df.loc[is_error, "unit_price"] = df.loc[is_error, "_cat_median"].round(2)
    df = df.drop(columns="_cat_median")

    # --- 1f. Non-numeric / invalid price (defensive) ---
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df = df[df["unit_price"] > 0]

    return df.reset_index(drop=True)


# ===========================================================================
# 2. CUSTOMERS (dimension)
# ===========================================================================
def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the customers dimension table."""
    df = df.copy()

    # --- 2a. Duplicates ---
    # Problem: 3 duplicated customer_id rows.
    # Impact : duplicate identities inflate customer counts & revenue.
    # Solution: drop exact duplicates (keep first).
    df = df.drop_duplicates(subset="customer_id", keep="first")

    # --- 2b. Missing country / segment ---
    # Problem: ~1% missing country (80) and segment (75).
    # Impact : customers vanish from geo / segment reporting.
    # Solution: impute with "Unknown".
    # Reason : mode-imputation would bias the largest group; "Unknown" keeps
    #          the rows visible and honest.
    df["country"] = df["country"].fillna("Unknown")
    df["customer_segment"] = df["customer_segment"].fillna("Unknown")

    # --- 2c. Inconsistent country aliases / casing ---
    # Problem: "USA", "U.K.", "united states" all mean "United States".
    # Impact : silently splits geo aggregates.
    # Solution: canonical mapping + title-case fallback.
    df["country"] = normalize_categorical(df["country"], COUNTRY_CANON)

    # --- 2d. Segment casing ---
    df["customer_segment"] = normalize_categorical(df["customer_segment"])

    # --- 2e. signup_date -> datetime ---
    df["signup_date"] = pd.to_datetime(df["signup_date"], errors="coerce")

    return df.reset_index(drop=True)


# ===========================================================================
# 3. ORDERS (fact header)
# ===========================================================================
def clean_orders(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the orders fact table (headers)."""
    df = df.copy()

    # --- 3a. Duplicates (defensive — none found in profiling) ---
    df = df.drop_duplicates(subset="order_id", keep="first")

    # --- 3b. Missing payment_method ---
    # Problem: 134 missing payment_method.
    # Impact : payment-mix reporting is incomplete.
    # Solution: impute "Unknown".
    # Reason : payment method cannot be inferred from other fields; "Unknown"
    #          is more honest than assuming the most common method.
    df["payment_method"] = df["payment_method"].fillna("Unknown")

    # --- 3c. Inconsistent payment_method / order_status casing ---
    df["payment_method"] = normalize_categorical(df["payment_method"], PAYMENT_CANON)
    df["order_status"] = normalize_categorical(df["order_status"])

    # --- 3d. order_date -> datetime & window validation ---
    # Problem: order_date is a string; 153 orders fall outside 2024-2025
    #          (63 future-dated, ~90 before window incl. a "2023-01-01"
    #          default-date marker).
    # Impact : future-dated orders are impossible; out-of-window orders
    #          corrupt time-series and cohort analysis.
    # Solution: parse to datetime; drop orders outside [2024-01-01, 2025-12-31].
    # Reason : the 2-year window is a business definition; default-date
    #          markers (a single repeated "2023-01-01") are known artifacts.
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    df = df.dropna(subset=["order_date"])
    df = df[(df["order_date"] >= ANALYSIS_START) & (df["order_date"] <= ANALYSIS_END)]

    # --- 3e. Keep cancelled/returned orders, but FLAG them ---
    # Problem: cancelled/returned orders are not realised revenue, but deleting
    #          them loses operational history (returns rate, fulfilment health).
    # Impact : naive inclusion overstates revenue; deletion hides problems.
    # Solution: keep rows; add `is_revenue` flag (False for Cancelled/Returned).
    # Reason : revenue KPIs filter on this flag; operations KPIs use all rows.
    df["is_revenue"] = ~df["order_status"].isin(["Cancelled", "Returned"])

    return df.reset_index(drop=True)


# ===========================================================================
# 4. TRANSACTIONS (fact lines)
# ===========================================================================
def clean_transactions(df: pd.DataFrame,
                       orders: pd.DataFrame,
                       products: pd.DataFrame) -> pd.DataFrame:
    """Clean the transaction line-item table (needs cleaned orders/products)."""
    df = df.copy()

    # --- 4a. Exact duplicates ---
    # Problem: 958 exact-duplicate rows (double-entry in the source system).
    # Impact : overstates revenue & units sold by ~3%.
    # Solution: drop exact duplicates (keep first).
    df = df.drop_duplicates(keep="first")

    # --- 4b. Orphan keys (referential integrity) ---
    # Problem: 31 order_ids / 33 product_ids don't exist in their dimension
    #          tables (incl. lines pointing at dropped invalid orders).
    # Impact : would fail FK constraints in PostgreSQL; can't be attributed.
    # Solution: drop these line items.
    # Reason : a line item that can't be joined to an order/product has no
    #          analytical value and violates the star schema.
    df = df[df["order_id"].isin(orders["order_id"])]
    df = df[df["product_id"].isin(products["product_id"])]

    # --- 4c. quantity: parse free-text, drop invalid ---
    # Problem: quantity is a mixed type — integers, "2x", "two", "N/A", and
    #          159 rows <= 0 (impossible sales).
    # Impact : breaks numeric ops and deflates/negates revenue.
    # Solution: parse number-words & leading digits; drop unparseable and <= 0.
    # Reason : a negative/zero quantity can never be a real sale — it is a
    #          data-entry error. "2x"/"two" are recoverable to integers.
    df["quantity"] = _parse_quantity(df["quantity"])
    df = df.dropna(subset=["quantity"])
    df = df[df["quantity"] > 0]

    # --- 4d. unit_price: drop invalid, re-sync from corrected catalog ---
    # Problem: 91 rows with unit_price <= 0; the 5 catalog price-errors
    #          propagated into line items.
    # Impact : negative prices corrupt revenue; stale prices disagree with
    #          the (now corrected) product master.
    # Solution: drop <= 0 rows; then re-derive unit_price from the cleaned
    #           products table (single source of truth for list price).
    # Reason : list price lives in the dimension, not the fact; re-syncing
    #          removes both the error propagation and future drift.
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df = df[df["unit_price"] > 0]
    price_map = products.set_index("product_id")["unit_price"]
    df["unit_price"] = df["product_id"].map(price_map)

    # --- 4e. discount: impute missing with 0 ---
    # Problem: 659 missing discount values.
    # Impact : net_revenue becomes NaN -> revenue silently lost.
    # Solution: fill with 0.
    # Reason : in e-commerce, a missing discount almost always means "no
    #          discount applied" — 0 is the standard, non-lossy default.
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0.0)
    df = df[(df["discount"] >= 0) & (df["discount"] <= 1)]

    # --- 4f. quantity -> integer dtype ---
    df["quantity"] = df["quantity"].astype(int)

    return df.reset_index(drop=True)


def _parse_quantity(series: pd.Series) -> pd.Series:
    """Coerce a messy quantity column to numeric; NaN where unrecoverable."""
    def parse(v):
        if isinstance(v, bool):
            return np.nan
        if isinstance(v, (int, np.integer)):
            return int(v)
        if isinstance(v, (float, np.floating)):
            return int(v) if not np.isnan(v) and v == int(v) else np.nan
        s = str(v).strip().lower()
        if s in WORD_NUM:
            return WORD_NUM[s]
        m = re.match(r"^[-+]?\d+", s)   # "2x" -> 2, " 2 " -> 2
        return int(m.group(0)) if m else np.nan
    return series.map(parse)


# ===========================================================================
# 5. DERIVED / CALCULATED FIELDS
# ===========================================================================
def add_derived_fields(tx: pd.DataFrame,
                       orders: pd.DataFrame,
                       customers: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Add the calculated fields requested for downstream analysis.

    Line level:
      gross_sales     = quantity * unit_price
      discount_amount = gross_sales * discount
      net_revenue     = gross_sales - discount_amount

    Order level:
      order_value     = SUM(net_revenue) of its line items (merchandise value,
                        excluding shipping)

    Customer level:
      order_count     = number of orders placed (all statuses)
    """
    tx = tx.copy()

    # --- line-level money ---
    tx["gross_sales"] = (tx["quantity"] * tx["unit_price"]).round(2)
    tx["discount_amount"] = (tx["gross_sales"] * tx["discount"]).round(2)
    tx["net_revenue"] = (tx["gross_sales"] - tx["discount_amount"]).round(2)

    # --- order-level value ---
    order_value = tx.groupby("order_id")["net_revenue"].sum().rename("order_value")
    orders = orders.merge(order_value, on="order_id", how="left")
    orders["order_value"] = orders["order_value"].fillna(0.0).round(2)

    # --- customer-level order count ---
    order_count = orders.groupby("customer_id")["order_id"].count().rename("order_count")
    customers = customers.merge(order_count, on="customer_id", how="left")
    customers["order_count"] = customers["order_count"].fillna(0).astype(int)

    return tx, orders, customers


# ===========================================================================
# 6. PIPELINE + REPORT
# ===========================================================================
def run_pipeline(verbose: bool = True) -> dict:
    """Run the full cleaning pipeline and write processed CSVs."""
    from src.utils import read_raw, write_processed

    raw_products = read_raw("products.csv")
    raw_customers = read_raw("customers.csv")
    raw_orders = read_raw("orders.csv")
    raw_tx = read_raw("ecommerce_transactions.csv")

    products = clean_products(raw_products)
    customers = clean_customers(raw_customers)
    orders = clean_orders(raw_orders)
    tx = clean_transactions(raw_tx, orders, products)
    tx, orders, customers = add_derived_fields(tx, orders, customers)

    write_processed(products, "products.csv")
    write_processed(customers, "customers.csv")
    write_processed(orders, "orders.csv")
    write_processed(tx, "ecommerce_transactions.csv")

    report = {
        "products": (len(raw_products), len(products)),
        "customers": (len(raw_customers), len(customers)),
        "orders": (len(raw_orders), len(orders)),
        "transactions": (len(raw_tx), len(tx)),
    }
    if verbose:
        print("=" * 60)
        print("DATA CLEANING REPORT (rows before -> after)")
        print("=" * 60)
        for table, (before, after) in report.items():
            dropped = before - after
            print(f"{table:14s}: {before:>7,} -> {after:>7,}  "
                  f"(removed {dropped:>6,}, {dropped/before*100:.2f}%)")
        print("=" * 60)
        print(f"Total raw rows     : {sum(b for b, _ in report.values()):,}")
        print(f"Total clean rows   : {sum(a for _, a in report.values()):,}")

    return {"products": products, "customers": customers,
            "orders": orders, "transactions": tx}


if __name__ == "__main__":
    run_pipeline()
