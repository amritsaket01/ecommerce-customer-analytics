"""
feature_engineering.py
======================
Reusable feature construction for the analytics + ML stages.

This module centralises the derived-feature logic so it is consistent between
the notebooks and any downstream consumer (Power BI, future retraining):

- churn modelling table (used by notebooks/06_churn_prediction.ipynb)
- RFM-derived aggregates

Note on scope: the raw -> clean transformations live in data_cleaning.py; the
RFM scoring lives in rfm_analysis.py. This module only builds *model-ready*
feature tables on top of those outputs.
"""
from __future__ import annotations

import pandas as pd

# Columns used as model features (numeric + categorical)
FEATURE_COLUMNS = ["frequency", "monetary", "avg_order_value",
                   "customer_segment", "country_grp"]
TARGET = "churned"


def build_churn_features(rfm: pd.DataFrame,
                         customers: pd.DataFrame,
                         churn_days: int = 180,
                         top_countries: int = 5) -> pd.DataFrame:
    """Build the churn-modelling table from RFM + customer data.

    Parameters
    ----------
    rfm : scored RFM table (needs frequency, monetary, recency, segment)
    customers : cleaned customers table (customer_id, customer_segment, country)
    churn_days : inactivity threshold that defines churn (default 180)
    top_countries : how many countries to keep as explicit dummies (rest -> Other)

    Returns
    -------
    DataFrame with:
        churned          (0/1) — target
        frequency        — number of orders
        monetary         — total net revenue
        avg_order_value  — monetary / frequency
        customer_segment — filled NaN -> "Unknown"
        country_grp      — top-N countries kept, else "Other"

    NOTE (leakage): `recency` is deliberately NOT included as a feature — churn
    is *defined by* inactivity, so recency is essentially the target itself.
    """
    df = rfm.merge(
        customers[["customer_id", "customer_segment", "country"]],
        on="customer_id", how="left",
    )

    # target
    df[TARGET] = (df["recency"] > churn_days).astype(int)

    # derived behavioural feature
    df["avg_order_value"] = df["monetary"] / df["frequency"]

    # high-cardinality categorical -> top-N + Other (avoids sparse dummies)
    top_n = df["country"].value_counts().head(top_countries).index
    df["country_grp"] = df["country"].where(df["country"].isin(top_n), "Other")

    # missing segment -> explicit category (not dropped)
    df["customer_segment"] = df["customer_segment"].fillna("Unknown")

    return df


def build_rfm_feature_table(orders: pd.DataFrame,
                            tx: pd.DataFrame,
                            customers: pd.DataFrame) -> pd.DataFrame:
    """Convenience: RFM + segment/country joined, for one-stop segmentation.

    Combines compute_rfm() with customer attributes so downstream consumers
    (e.g. Power BI export) get a single enriched table.
    """
    from src.rfm_analysis import compute_rfm, score_rfm

    rfm = score_rfm(compute_rfm(orders, tx))
    return rfm.merge(
        customers[["customer_id", "country", "customer_segment"]],
        on="customer_id", how="left",
    )
