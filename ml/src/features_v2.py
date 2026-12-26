"""
Improved features for MediPredict AI (Stage C2, SIMULATED data).

Builds on ml/src/features.py and adds 6 more features. Every feature still
uses ONLY information available on or before the reading date.
"""

import pandas as pd

from ml.src.features import (
    CONTEXT_COLUMNS,
    FEATURE_COLUMNS,
    ID_COLUMNS,
    build_features,
)

RETURN_CAP = 90  # days_since_return is capped at this value

NEW_FEATURES = [
    "temp_mean_7d",
    "vib_mean_7d",
    "temp_vs_baseline",
    "vib_vs_baseline",
    "error_vs_baseline",
    "days_since_return",
]

FEATURE_COLUMNS_V2 = FEATURE_COLUMNS + NEW_FEATURES

# The four feature sets compared in Stage C2.
FEATURE_SETS = {
    "A: current (19)": FEATURE_COLUMNS,
    "B: current minus age": [c for c in FEATURE_COLUMNS if c != "asset_age_years"],
    "C: current + new": FEATURE_COLUMNS_V2,
    "D: current + new minus age": [c for c in FEATURE_COLUMNS_V2 if c != "asset_age_years"],
}


def _roll_mean(df: pd.DataFrame, col: str, window: int) -> pd.Series:
    return df.groupby("asset_id")[col].transform(
        lambda s: s.rolling(window, min_periods=window).mean()
    )


def _past_baseline(df: pd.DataFrame, col: str) -> pd.Series:
    """The asset's own average of `col` over all PAST readings (today excluded)."""
    return df.groupby("asset_id")[col].transform(
        lambda s: s.expanding(min_periods=30).mean().shift(1)
    )


def _days_since_return(df: pd.DataFrame) -> pd.Series:
    """Readings since the asset last came back after a gap in the data (for example a repair).

    The first stretch of each asset is treated as 'long ago' (the cap). Needs df
    sorted by asset_id and date.
    """
    gap_days = df.groupby("asset_id")["date"].diff().dt.days
    new_segment = (gap_days > 1).astype(int)
    segment = new_segment.groupby(df["asset_id"]).cumsum()
    position = df.groupby(["asset_id", segment]).cumcount() + 1
    value = position.clip(upper=RETURN_CAP)
    return value.where(segment > 0, RETURN_CAP)


def build_features_v2(readings: pd.DataFrame, assets: pd.DataFrame) -> pd.DataFrame:
    """Stage C features plus the 6 new ones. Warm-up rows still contain NaN; callers drop them."""
    df = build_features(readings, assets).copy()

    df["temp_mean_7d"] = _roll_mean(df, "temperature_c", 7)
    df["vib_mean_7d"] = _roll_mean(df, "vibration_mm_s", 7)
    df["temp_vs_baseline"] = df["temp_mean_7d"] - _past_baseline(df, "temperature_c")
    df["vib_vs_baseline"] = df["vib_mean_7d"] - _past_baseline(df, "vibration_mm_s")
    df["error_vs_baseline"] = df["error_mean_7d"] - _past_baseline(df, "error_count_daily")
    df["days_since_return"] = _days_since_return(df)

    return df[ID_COLUMNS + CONTEXT_COLUMNS + FEATURE_COLUMNS_V2]
