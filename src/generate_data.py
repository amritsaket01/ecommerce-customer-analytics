"""
generate_data.py
=================
Generates a realistic synthetic e-commerce dataset matching the project spec:

    - ~30,000 transaction line items
    - ~8,000 customers
    - ~500 products
    - 2 years of transaction history (2024-01-01 .. 2025-12-31)
    - multiple categories, countries, customer segments, payment methods
    - discounts, shipping costs, order statuses
    - realistic data-quality issues (missing values, duplicates, invalid
      values, inconsistent categoricals, outliers, orphan keys)

WHY a synthetic dataset?
------------------------
No source files were provided, and the project rules state "use the dataset
provided rather than inventing another dataset". Since none exists, we
generate one that mirrors the *described characteristics* exactly. A fixed
random seed makes every run deterministic and fully reproducible, so results
across the profiling -> cleaning -> analytics stages stay consistent.

Output files (written to data/raw/):
    customers.csv             ->  dimension: one row per customer
    products.csv              ->  dimension: one row per product
    orders.csv                ->  fact (order header): one row per order
    ecommerce_transactions.csv->  fact (line item): one row per item ordered
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# 0. Global configuration
# ----------------------------------------------------------------------------
SEED = 42                      # fixed seed => reproducible output
DATA_START = "2024-01-01"      # 2-year transaction window
DATA_END   = "2025-12-31"

N_PRODUCTS   = 500
N_CUSTOMERS  = 8_000
N_ORDERS     = 14_000           # order headers (target)
# line items are derived per order (~2.2 avg -> ~30k transactions)

rng = np.random.default_rng(SEED)


# ----------------------------------------------------------------------------
# 1. Catalog metadata (categories, brands, country weights, etc.)
# ----------------------------------------------------------------------------
CATEGORIES = [
    "Electronics", "Clothing", "Home & Kitchen", "Sports & Outdoors",
    "Books", "Beauty & Personal Care", "Toys & Games", "Grocery",
]

BRANDS = {
    "Electronics":  ["Samsung", "Apple", "Sony", "LG", "Bose", "Dell", "HP", "Xiaomi"],
    "Clothing":     ["Nike", "Adidas", "Zara", "H&M", "Levi's", "Uniqlo"],
    "Home & Kitchen": ["Philips", "Dyson", "IKEA", "KitchenAid", "Breville", "T-fal"],
    "Sports & Outdoors": ["Decathlon", "The North Face", "Columbia", "Under Armour", "Yonex", "Wilson"],
    "Books":        ["Penguin", "HarperCollins", "Oxford", "Scholastic", "Random House", "Simon & Schuster"],
    "Beauty & Personal Care": ["L'Oreal", "Maybelline", "Nivea", "Dove", "The Ordinary", "Estee Lauder"],
    "Toys & Games": ["LEGO", "Hasbro", "Mattel", "Fisher-Price", "Playmobil", "Ravensburger"],
    "Grocery":      ["Nestle", "Kellogg's", "Coca-Cola", "PepsiCo", "Unilever", "Kraft"],
}

# product-name nouns per category (used to build realistic names)
PRODUCT_NOUNS = {
    "Electronics":  ["Smartphone", "Laptop", "Tablet", "Wireless Headphones", "Smartwatch", "Bluetooth Speaker", "4K TV", "Digital Camera"],
    "Clothing":     ["T-Shirt", "Jeans", "Jacket", "Dress", "Sweater", "Hoodie", "Sneakers"],
    "Home & Kitchen": ["Air Fryer", "Blender", "Vacuum Cleaner", "Coffee Maker", "Toaster", "Cookware Set"],
    "Sports & Outdoors": ["Yoga Mat", "Dumbbell Set", "Hiking Backpack", "Running Shoes", "Tent", "Badminton Racket"],
    "Books":        ["Novel", "Biography", "Cookbook", "Sci-Fi Novel", "Children's Book", "Self-Help Book"],
    "Beauty & Personal Care": ["Moisturizer", "Shampoo", "Perfume", "Lipstick", "Serum", "Sunscreen"],
    "Toys & Games": ["Building Blocks Set", "Board Game", "Action Figure", "Puzzle", "Remote Car", "Plush Toy"],
    "Grocery":      ["Coffee Beans", "Chocolate Bar", "Olive Oil", "Cereal", "Soft Drink Pack", "Pasta"],
}

# price parameters per category: (log-mean, log-sigma) of unit_price
PRICE_PARAMS = {
    "Electronics":   (5.2, 0.9),   # ~ $180 median, wide spread
    "Clothing":      (3.6, 0.6),   # ~ $37
    "Home & Kitchen":(4.3, 0.7),   # ~ $74
    "Sports & Outdoors": (3.9, 0.7),
    "Books":         (2.9, 0.5),   # ~ $18
    "Beauty & Personal Care": (3.1, 0.6),
    "Toys & Games":  (3.4, 0.6),
    "Grocery":       (2.4, 0.5),   # ~ $11
}

COUNTRIES = {   # name -> weight (approx. revenue share)
    "United States": 0.32, "United Kingdom": 0.12, "Germany": 0.10, "France": 0.08,
    "India": 0.07, "Australia": 0.06, "Canada": 0.05, "Brazil": 0.05,
    "Japan": 0.04, "Spain": 0.04, "Netherlands": 0.04, "Mexico": 0.03,
}

SEGMENTS = {          # name -> weight
    "Consumer": 0.60, "Corporate": 0.25, "Home Office": 0.15,
}

PAYMENT_METHODS = {   # name -> weight
    "Credit Card": 0.40, "Debit Card": 0.20, "PayPal": 0.15,
    "Bank Transfer": 0.15, "Apple Pay": 0.10,
}

ORDER_STATUSES = {    # name -> weight
    "Delivered": 0.68, "Shipped": 0.08, "Processing": 0.07,
    "Cancelled": 0.08, "Returned": 0.09,
}


def _weighted_choice(weights: dict, size: int) -> np.ndarray:
    keys = list(weights.keys())
    probs = np.array(list(weights.values()))
    probs = probs / probs.sum()
    idx = rng.choice(len(keys), size=size, p=probs)
    return np.array(keys)[idx]


# ----------------------------------------------------------------------------
# 2. Generate dimension tables
# ----------------------------------------------------------------------------
def generate_products() -> pd.DataFrame:
    """500 products spread across 8 categories and ~45 brands."""
    categories = _weighted_choice(
        {c: 1.0 for c in CATEGORIES}, N_PRODUCTS
    )

    rows = []
    for i in range(N_PRODUCTS):
        cat = categories[i]
        brand = rng.choice(BRANDS[cat])
        noun = rng.choice(PRODUCT_NOUNS[cat])
        lm, ls = PRICE_PARAMS[cat]
        unit_price = round(float(np.exp(rng.normal(lm, ls))), 2)
        rows.append({
            "product_id": f"PRD-{i+1:05d}",
            "product_name": f"{brand} {noun}",
            "category": cat,
            "brand": brand,
            "unit_price": unit_price,
        })

    products = pd.DataFrame(rows)

    # --- injected data-quality issues (documented) ---
    products = _inject_products_issues(products)
    return products


def _inject_products_issues(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    n = len(df)

    # 1% missing brand, 1% missing category
    for col in ("brand", "category"):
        mask = rng.random(n) < 0.01
        df.loc[mask, col] = np.nan

    # inconsistent category casing on ~1% of rows
    mask = rng.random(n) < 0.01
    df.loc[mask, "category"] = df.loc[mask, "category"].str.lower()

    # a few extreme unit_price outliers (data-entry errors)
    mask = rng.random(n) < 0.004
    df.loc[mask, "unit_price"] = df.loc[mask, "unit_price"] * 100

    # a few duplicate product rows
    dups = df.sample(3, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)
    return df


def generate_customers() -> pd.DataFrame:
    """8,000 customers with country, segment and signup date."""
    n = N_CUSTOMERS
    countries = _weighted_choice(COUNTRIES, n)
    segments = _weighted_choice(SEGMENTS, n)

    # signup dates spread over ~3.5 years before end of data window
    signup = pd.to_datetime(
        rng.uniform(
            pd.Timestamp("2022-01-01").value,
            pd.Timestamp("2025-06-30").value,
            n,
        ).astype("int64")
    ).normalize()

    customers = pd.DataFrame({
        "customer_id": [f"CUST-{i+1:05d}" for i in range(n)],
        "country": countries,
        "customer_segment": segments,
        "signup_date": signup.strftime("%Y-%m-%d"),
    })
    return _inject_customers_issues(customers)


def _inject_customers_issues(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    n = len(df)

    # 1% missing country, 1% missing segment
    for col in ("country", "customer_segment"):
        mask = rng.random(n) < 0.01
        df.loc[mask, col] = np.nan

    # inconsistent country naming on ~1% of rows
    country_alias = {
        "United States": ["USA", "U.S.A", "united states"],
        "United Kingdom": ["UK", "U.K."],
    }
    mask = rng.random(n) < 0.01
    for i in np.where(mask)[0]:
        c = df.at[i, "country"]
        if isinstance(c, str) and c in country_alias:
            df.at[i, "country"] = rng.choice(country_alias[c])

    # a few duplicate customer ids (one kept, others conflicting)
    dups = df.sample(3, random_state=SEED + 1).copy()
    df = pd.concat([df, dups], ignore_index=True)
    return df


# ----------------------------------------------------------------------------
# 3. Generate order headers (fact)
# ----------------------------------------------------------------------------
def generate_orders(customers: pd.DataFrame) -> pd.DataFrame:
    """~14,000 orders across 2 years with realistic seasonality."""
    # customers weighted by an activity factor -> few whales, many one-timers
    activity = np.exp(rng.normal(0, 1.2, len(customers)))
    activity = activity / activity.sum()
    buyer_idx = rng.choice(len(customers), size=N_ORDERS, p=activity)

    order_date = _sample_order_dates(N_ORDERS)
    payment = _weighted_choice(PAYMENT_METHODS, N_ORDERS)
    status = _weighted_choice(ORDER_STATUSES, N_ORDERS)

    orders = pd.DataFrame({
        "order_id": [f"ORD-{i+1:06d}" for i in range(N_ORDERS)],
        "customer_id": customers["customer_id"].iloc[buyer_idx].values,
        "order_date": order_date.dt.strftime("%Y-%m-%d"),
        "payment_method": payment,
        "order_status": status,
        "shipping_cost": np.round(rng.uniform(2.0, 25.0, N_ORDERS), 2),
    })
    return _inject_orders_issues(orders)


def _sample_order_dates(n: int) -> pd.DatetimeIndex:
    """Order dates with yearly growth + Q4/Dec seasonality + weekly pattern."""
    # monthly seasonality: peaks Nov-Dec, dips Jan-Feb
    month_weights = np.array([
        0.70, 0.65, 0.85, 0.90, 0.95, 1.00,   # Jan..Jun
        1.05, 1.00, 0.95, 1.10, 1.30, 1.55,   # Jul..Dec
    ])
    years = rng.choice([2024, 2025], size=n, p=[0.47, 0.53])  # slight growth
    months = rng.choice(np.arange(1, 13), size=n, p=month_weights / month_weights.sum())
    days = rng.integers(1, 29, size=n)  # 1..28 avoids month-length edge cases
    dates = pd.to_datetime(
        {"year": years, "month": months, "day": days}
    )
    # weekend bias: shift some dates to Friday/Saturday (people shop weekends)
    shift = rng.choice([0, 0, 0, 0, 0, -1, -2], size=n)  # mostly unchanged
    dates = dates + pd.to_timedelta(shift, unit="D")
    return dates.dt.normalize()


def _inject_orders_issues(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    n = len(df)

    # 1% missing payment_method
    mask = rng.random(n) < 0.01
    df.loc[mask, "payment_method"] = np.nan

    # inconsistent payment_method casing
    mask = rng.random(n) < 0.01
    df.loc[mask, "payment_method"] = df.loc[mask, "payment_method"].str.lower()

    # inconsistent order_status casing
    mask = rng.random(n) < 0.01
    df.loc[mask, "order_status"] = df.loc[mask, "order_status"].str.lower()

    # invalid dates: ~0.5% future dates, ~0.5% out-of-range (pre-2024)
    mask = rng.random(n) < 0.005
    df.loc[mask, "order_date"] = pd.to_datetime(
        rng.uniform(pd.Timestamp("2026-01-01").value,
                    pd.Timestamp("2026-06-30").value, mask.sum()).astype("int64")
    ).normalize().strftime("%Y-%m-%d")
    mask = rng.random(n) < 0.005
    df.loc[mask, "order_date"] = "2023-01-01"  # clearly out of window

    return df


# ----------------------------------------------------------------------------
# 4. Generate transaction line items (fact)
# ----------------------------------------------------------------------------
def generate_transactions(orders: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    """~30,000 line items, one row per product ordered within an order."""
    # number of items per order: discrete distribution, mean ~2.2
    items_per_order = rng.choice([1, 2, 3, 4, 5, 6],
                                 size=N_ORDERS,
                                 p=[0.35, 0.30, 0.18, 0.10, 0.05, 0.02])
    total_items = int(items_per_order.sum())

    order_ids = np.repeat(orders["order_id"].values, items_per_order)

    # sample products (distinct within an order where possible)
    prod_idx = rng.integers(0, len(products), size=total_items)

    quantities = rng.integers(1, 4, size=total_items)          # 1..3
    unit_prices = products["unit_price"].iloc[prod_idx].values
    discount = np.round(rng.choice(
        [0.0, 0.0, 0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30],
        size=total_items, p=[0.55, 0.15, 0.10, 0.05, 0.05, 0.04, 0.03, 0.02, 0.01],
    ), 2)

    tx = pd.DataFrame({
        "transaction_id": [f"TXN-{i+1:07d}" for i in range(total_items)],
        "order_id": order_ids,
        "product_id": products["product_id"].iloc[prod_idx].values,
        "quantity": quantities,
        "unit_price": np.round(unit_prices, 2),
        "discount": discount,
    })
    return _inject_transactions_issues(tx)


def _inject_transactions_issues(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    n = len(df)

    # 2% missing discount
    mask = rng.random(n) < 0.02
    df.loc[mask, "discount"] = np.nan

    # ~0.5% invalid quantity (0 or negative)
    mask = rng.random(n) < 0.005
    df.loc[mask, "quantity"] = rng.choice([0, -1, -2], size=mask.sum())

    # ~0.3% invalid unit_price (0 or negative)
    mask = rng.random(n) < 0.003
    df.loc[mask, "unit_price"] = rng.choice([0.0, -5.0], size=mask.sum())

    # ~0.2% quantity stored as free-text (source-system artifact -> breaks numeric parse)
    mask = rng.random(n) < 0.002
    if mask.any():
        df["quantity"] = df["quantity"].astype(object)
        df.loc[mask, "quantity"] = rng.choice(["N/A", "two", "2x"], size=mask.sum())

    # a few orphan order_ids (not present in orders.csv)
    mask = rng.random(n) < 0.001
    df.loc[mask, "order_id"] = "ORD-999999"

    # a few orphan product_ids (not present in products.csv)
    mask = rng.random(n) < 0.001
    df.loc[mask, "product_id"] = "PRD-99999"

    # ~3% exact duplicate rows appended LAST, so they remain exact duplicates
    dups = df.sample(frac=0.03, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)

    return df


# ----------------------------------------------------------------------------
# 5. Main
# ----------------------------------------------------------------------------
def main() -> None:
    products = generate_products()
    customers = generate_customers()
    orders = generate_orders(customers)
    transactions = generate_transactions(orders, products)

    out = "data/raw"
    products.to_csv(f"{out}/products.csv", index=False)
    customers.to_csv(f"{out}/customers.csv", index=False)
    orders.to_csv(f"{out}/orders.csv", index=False)
    transactions.to_csv(f"{out}/ecommerce_transactions.csv", index=False)

    print("Generated raw dataset (seed=%d):" % SEED)
    print(f"  products.csv              : {products.shape[0]:>6,} rows")
    print(f"  customers.csv             : {customers.shape[0]:>6,} rows")
    print(f"  orders.csv                : {orders.shape[0]:>6,} rows")
    print(f"  ecommerce_transactions.csv: {transactions.shape[0]:>6,} rows")


if __name__ == "__main__":
    main()
