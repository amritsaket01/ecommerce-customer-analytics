"""
rfm_analysis.py
===============
Stage 6 — RFM customer segmentation.

RFM (Recency, Frequency, Monetary) is a proven behavioural segmentation method
that scores customers on three axes of purchase behaviour. It needs no ML, is
fully explainable, and maps directly to marketing actions — which is why it is
the industry-standard first segmentation for e-commerce.

Definitions (per active customer, using NET REVENUE):
    Recency   — days since the customer's most recent (revenue) order
    Frequency — number of distinct orders placed
    Monetary  — total net revenue contributed

Scoring method
--------------
- **Recency** and **Monetary** are scored 1–5 by QUINTILE (5 = best). These
  two axes are well-distributed, so quantiles are meaningful.
- **Frequency** is scored with FIXED, interpretable buckets
  (1 → 1, 2 → 2, 3 → 3, 4–5 → 4, 6+ → 5). WHY: 45% of active customers have
  exactly one order, so quintile binning here would arbitrarily split
  identical customers across scores 1 and 2 — a known trap. A customer with
  one order is *meaningfully* "score 1"; there is no ranking among equals.
- Recency is INVERTED so that score 5 = most recent (fewest days).

The reference date ("now") is max(order_date) + 1 day — i.e. "as of the last
transaction in the data". In production this would be `CURRENT_DATE`.
"""
from __future__ import annotations

import pandas as pd

SEGMENT_ORDER = [
    "Champions", "Loyal Customers", "Potential Loyalists", "New Customers",
    "Cannot Lose Them", "At Risk", "Lost Customers", "Hibernating",
]


def compute_rfm(orders: pd.DataFrame, tx: pd.DataFrame) -> pd.DataFrame:
    """Build the RFM table from cleaned orders + transaction line items.

    Only REVENUE-generating orders (is_revenue=True) count — a customer whose
    orders were all cancelled/returned has not meaningfully 'purchased'.
    """
    rev = tx.merge(
        orders[["order_id", "customer_id", "order_date", "is_revenue"]],
        on="order_id",
    )
    rev = rev[rev["is_revenue"]]

    now = rev["order_date"].max() + pd.Timedelta(days=1)

    rfm = rev.groupby("customer_id").agg(
        last_order=("order_date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("net_revenue", "sum"),
    )
    rfm["recency"] = (now - rfm["last_order"]).dt.days
    rfm = rfm.drop(columns="last_order")
    rfm["monetary"] = rfm["monetary"].round(2)
    rfm["frequency"] = rfm["frequency"].astype(int)
    rfm["recency"] = rfm["recency"].astype(int)
    rfm["now"] = now  # record the reference date used
    return rfm.reset_index()


def _quintile_score(series: pd.Series, reverse: bool = False) -> pd.Series:
    """Score 1..5 by quintile. `reverse=True` makes SMALL values score 5
    (used for recency, where fewer days is better)."""
    s = -series if reverse else series
    return pd.qcut(s.rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)


def _frequency_score(frequency: pd.Series) -> pd.Series:
    """Score order-count with FIXED buckets (see module docstring for why)."""
    return pd.cut(frequency,
                  bins=[0, 1, 2, 3, 5, float("inf")],
                  labels=[1, 2, 3, 4, 5],
                  right=True).astype(int)


def score_rfm(rfm: pd.DataFrame) -> pd.DataFrame:
    """Add R / F / M scores (1-5) and the combined RFM score + segment."""
    rfm = rfm.copy()
    rfm["R"] = _quintile_score(rfm["recency"], reverse=True)   # 5 = most recent
    rfm["F"] = _frequency_score(rfm["frequency"])              # 5 = 6+ orders
    rfm["M"] = _quintile_score(rfm["monetary"])                # 5 = highest value

    # classic concatenated score ("555" = champion) kept as an integer
    rfm["rfm_score"] = rfm["R"] * 100 + rfm["F"] * 10 + rfm["M"]
    rfm["segment"] = rfm.apply(_assign_segment, axis=1)
    return rfm


def _assign_segment(row: pd.Series) -> str:
    """Priority-ordered, mutually-exclusive segment rules (scores 1-5).

    Order matters: later rules only see customers not matched above.
    """
    R, F, M = row["R"], row["F"], row["M"]

    if R >= 4 and F >= 4 and M >= 4:          # recent, frequent, high value
        return "Champions"
    if F >= 4:                                # frequent buyers (rest)
        return "Loyal Customers"
    if R >= 4 and F >= 2:                     # recent, some repeat — growing
        return "Potential Loyalists"
    if R >= 4 and F == 1:                     # recent, single purchase
        return "New Customers"
    if R <= 2 and M >= 4:                     # high value, gone quiet — urgent
        return "Cannot Lose Them"
    if R <= 2 and F >= 2:                     # repeat buyers, now dormant
        return "At Risk"
    if R <= 2 and F == 1:                     # one-time, long dormant
        return "Lost Customers"
    return "Hibernating"                      # moderate recency (R = 3)


def summarize(rfm_scored: pd.DataFrame) -> pd.DataFrame:
    """One-row-per-segment summary: size, revenue, and share."""
    seg = rfm_scored.groupby("segment").agg(
        customers=("customer_id", "nunique"),
        total_revenue=("monetary", "sum"),
        avg_monetary=("monetary", "mean"),
        avg_recency=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
    )
    seg["revenue_share_pct"] = (100 * seg["total_revenue"] / seg["total_revenue"].sum()).round(1)
    seg["avg_monetary"] = seg["avg_monetary"].round(2)
    seg["avg_recency"] = seg["avg_recency"].round(0)
    seg["avg_frequency"] = seg["avg_frequency"].round(1)
    return seg.reindex(SEGMENT_ORDER)


def score_thresholds(rfm: pd.DataFrame) -> pd.DataFrame:
    """Return the value range that maps to each score (1-5) per axis.

    This makes the segmentation fully auditable: you can see exactly what
    "Recency = 5" means in days, "Frequency = 5" in orders, etc.
    """
    rfm = rfm.copy()
    rfm["_R"] = _quintile_score(rfm["recency"], reverse=True)
    rfm["_F"] = _frequency_score(rfm["frequency"])
    rfm["_M"] = _quintile_score(rfm["monetary"])

    rows = []
    for col, score_col, name in [
        ("recency", "_R", "Recency (days)"),
        ("frequency", "_F", "Frequency (orders)"),
        ("monetary", "_M", "Monetary ($)"),
    ]:
        agg = (rfm.groupby(score_col)[col]
                  .agg(min="min", max="max")
                  .reset_index()
                  .rename(columns={score_col: "score"}))
        agg["metric"] = name
        rows.append(agg)
    return pd.concat(rows, ignore_index=True)[["metric", "score", "min", "max"]]
