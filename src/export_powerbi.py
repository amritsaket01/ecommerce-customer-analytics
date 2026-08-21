"""
export_powerbi.py
=================
Stage 8 — Export analysis-ready tables for Power BI.

Copies the clean, enriched tables into powerbi/data/ and reshapes a couple of
them into Power BI-friendly (long/tidy) formats, so the dashboard can be built
by simply importing the folder. No transformation logic happens in Power BI
beyond DAX measures — single source of truth stays in Python/SQL.

Output (powerbi/data/):
    customers.csv, products.csv, orders.csv, order_items.csv
    rfm_scored.csv              <- RFM segment per customer
    cohort_retention_long.csv   <- cohort x month_index x retention% (tidy)
    monthly_kpis.csv            <- pre-aggregated monthly summary (convenience)

Run:  python -m src.export_powerbi
"""
from __future__ import annotations

import pandas as pd

from src.utils import PROCESSED, project_root

PBI = project_root() / "powerbi" / "data"


def main() -> None:
    PBI.mkdir(parents=True, exist_ok=True)

    customers = pd.read_csv(PROCESSED / "customers.csv", parse_dates=["signup_date"])
    products = pd.read_csv(PROCESSED / "products.csv")
    orders = pd.read_csv(PROCESSED / "orders.csv", parse_dates=["order_date"])
    tx = pd.read_csv(PROCESSED / "ecommerce_transactions.csv")
    rfm = pd.read_csv(PROCESSED / "rfm_scored.csv")
    cohort = pd.read_csv(PROCESSED / "cohort_retention.csv")

    # 1. base tables (rename transactions -> order_items for the BI model)
    customers.to_csv(PBI / "customers.csv", index=False)
    products.to_csv(PBI / "products.csv", index=False)
    orders.to_csv(PBI / "orders.csv", index=False)
    tx.to_csv(PBI / "order_items.csv", index=False)
    rfm.to_csv(PBI / "rfm_scored.csv", index=False)

    # 2. cohort retention -> tidy (long) format for easy matrix/line visuals
    long = cohort.melt(
        id_vars="cohort_month", var_name="month_index", value_name="retention_pct"
    )
    long["month_index"] = long["month_index"].astype(int)
    long.to_csv(PBI / "cohort_retention_long.csv", index=False)

    # 3. convenience monthly KPI table (mirrors the SQL monthly trend)
    rev = tx.merge(orders[["order_id", "customer_id", "order_date", "is_revenue"]],
                   on="order_id")
    rev = rev[rev["is_revenue"]]
    rev["month"] = rev["order_date"].dt.to_period("M").astype(str)
    monthly = rev.groupby("month").agg(
        net_revenue=("net_revenue", "sum"),
        orders=("order_id", "nunique"),
        customers=("customer_id", "nunique"),
        units=("quantity", "sum"),
    ).reset_index()
    monthly["aov"] = (monthly["net_revenue"] / monthly["orders"]).round(2)
    monthly["net_revenue"] = monthly["net_revenue"].round(2)
    monthly.to_csv(PBI / "monthly_kpis.csv", index=False)

    print("Exported to powerbi/data/:")
    for f in sorted(PBI.glob("*.csv")):
        print(f"  {f.name:28s} {len(pd.read_csv(f)):>7,} rows")


if __name__ == "__main__":
    main()
