"""
utils.py
========
Shared helpers for the E-Commerce Customer Analytics project:
project-root resolution, I/O, and safe categorical normalisation.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def project_root() -> Path:
    """Absolute path of the project root (the directory containing src/)."""
    return Path(__file__).resolve().parent.parent


RAW = project_root() / "data" / "raw"
PROCESSED = project_root() / "data" / "processed"


def read_raw(name: str) -> pd.DataFrame:
    """Read a raw CSV from data/raw/."""
    return pd.read_csv(RAW / name)


def write_processed(df: pd.DataFrame, name: str) -> None:
    """Write a cleaned DataFrame to data/processed/."""
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(PROCESSED / name, index=False)


# ---------------------------------------------------------------------------
# Categorical normalisation
# ---------------------------------------------------------------------------
def normalize_categorical(series: pd.Series, canon_map: dict | None = None) -> pd.Series:
    """
    Normalise a categorical column for consistent analysis.

    - strips whitespace
    - maps known lowercase / alias values to a canonical form (canon_map)
    - falls back to title-casing any remaining lowercase values

    NOTE: not suitable for columns whose canonical values contain acronyms or
    apostrophes (e.g. brand names like "L'Oreal", "H&M", "Levi's") — those are
    handled separately or left untouched.
    """
    canon_map = canon_map or {}

    def norm(v):
        if not isinstance(v, str):
            return v  # keep NaN -> handled by imputation elsewhere
        v = v.strip()
        low = v.lower()
        if low in canon_map:
            return canon_map[low]
        return v.title()

    return series.map(norm)
