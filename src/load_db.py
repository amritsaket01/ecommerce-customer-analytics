"""
load_db.py
==========
Stage 3 — Load the cleaned CSVs (data/processed/) into PostgreSQL.

Uses psycopg2's COPY for bulk loading (fast, professional) and is idempotent:
it applies schema.sql, then truncates + reloads every table.

Connection settings are read from environment variables (12-factor style):

    PGHOST (default localhost), PGPORT (5432), PGDATABASE (ecommerce),
    PGUSER (analyst), PGPASSWORD (analyst)

Run:  python -m src.load_db
"""
from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
import psycopg2

from src.utils import PROCESSED

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_SQL = PROJECT_ROOT / "sql" / "schema.sql"

CONN = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "dbname": os.getenv("PGDATABASE", "ecommerce"),
    "user": os.getenv("PGUSER", "analyst"),
    "password": os.getenv("PGPASSWORD", "analyst"),
}

# map processed CSV -> (table, ordered column list)
LOAD_PLAN = [
    ("customers.csv", "customers",
     ["customer_id", "country", "customer_segment", "signup_date", "order_count"]),
    ("products.csv", "products",
     ["product_id", "product_name", "category", "brand", "unit_price"]),
    ("orders.csv", "orders",
     ["order_id", "customer_id", "order_date", "payment_method", "order_status",
      "shipping_cost", "is_revenue", "order_value"]),
    ("ecommerce_transactions.csv", "order_items",
     ["transaction_id", "order_id", "product_id", "quantity", "unit_price",
      "discount", "gross_sales", "discount_amount", "net_revenue"]),
]


def _to_copy_buffer(df: pd.DataFrame, columns: list[str]) -> io.StringIO:
    """Serialize a DataFrame (selected columns) to a CSV buffer for COPY."""
    out = df[columns].copy()

    # PostgreSQL COPY expects boolean literals like 'true'/'false'
    if "is_revenue" in out.columns:
        out["is_revenue"] = out["is_revenue"].map(
            lambda v: "true" if str(v).lower() in ("true", "1", "t") else "false"
        )

    buf = io.StringIO()
    out.to_csv(buf, index=False, header=False, na_rep="")
    buf.seek(0)
    return buf


def apply_schema(cur) -> None:
    """Execute schema.sql (drops + recreates tables)."""
    cur.execute(SCHEMA_SQL.read_text(encoding="utf-8"))


def load_table(cur, df: pd.DataFrame, table: str, columns: list[str]) -> int:
    """Bulk-load one table via COPY. Returns row count."""
    cur.execute(f"TRUNCATE TABLE {table} CASCADE")
    buf = _to_copy_buffer(df, columns)
    col_list = ", ".join(columns)
    cur.copy_expert(
        f"COPY {table} ({col_list}) FROM STDIN WITH (FORMAT csv)",
        buf,
    )
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    return cur.fetchone()[0]


def main() -> None:
    conn = psycopg2.connect(**CONN)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            apply_schema(cur)
            conn.commit()
            print("schema.sql applied")
            for csv_name, table, cols in LOAD_PLAN:
                df = pd.read_csv(PROCESSED / csv_name)
                n = load_table(cur, df, table, cols)
                conn.commit()
                print(f"  loaded {table:12s} <- {csv_name:28s} {n:>7,} rows")
    finally:
        conn.close()

    print("\nDatabase loaded: "
          f"postgresql://{CONN['user']}@{CONN['host']}:{CONN['port']}/{CONN['dbname']}")


if __name__ == "__main__":
    main()
