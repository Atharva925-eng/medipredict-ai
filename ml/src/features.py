"""
Feature engineering for MediPredict AI (SIMULATED data).

Every feature uses ONLY information available on or before the reading date,
so the same function can later score new readings in the application.
Failure labels (the target) are built separately by add_target().
"""

import numpy as np
import pandas as pd

from ml.src import config
from ml.src import fleet_spec as fs

ID_COLUMNS = ["asset_id", "date"]

# Extra columns kept for explanations later (not used by the model directly).
CONTEXT_COLUMNS = [
    "asset_type",
    "usage_mean_7d",
    "usage_baseline",
    "days_since_last_service",
    "service_interval_days",
]

ASSET_TYPE_COLUMNS = ["type_" + t.replace(" ", "_") for t in fs.ASSET_TYPES]

NUMERIC_FEATURES = [
    "usage_hours_today",
    "usage_ratio_7d",
    "temperature_c",
    "temp_change_30d",
    "vibration_mm_s",
    "vib_change_30d",
    "error_count_daily",
    "error_mean_7d",
    "error_mean_30d",
    "error_increase",
    "service_overdue_days",
    "service_interval_ratio",
    "asset_age_years",
    "ambient_humidity_pct",
]

FEATURE_COLUMNS = NUMERIC_FEATURES + ASSET_TYPE_COLUMNS

SPLIT_NAMES = ["train", "val", "test"]


def _roll_mean(df: pd.DataFrame, col: str, window: int) -> pd.Series:
    """Rolling mean over the last `window` readings of the same asset (includes today)."""
    return df.groupby("asset_id")[col].transform(
        lambda s: s.rolling(window, min_periods=window).mean()
    )


def build_features(readings: pd.DataFrame, assets: pd.DataFrame) -> pd.DataFrame:
    """Return one row per reading with past-only features.

    The first ~30 readings of each asset have missing (NaN) rolling features.
    Callers drop those warm-up rows.
    """
    df = readings.merge(
        assets[["asset_id", "asset_type", "install_year"]], on="asset_id", how="left"
    )
    df = df.sort_values(["asset_id", "date"]).reset_index(drop=True)

    # Usage compared with the asset's own usual level (past readings only).
    df["usage_mean_7d"] = _roll_mean(df, "usage_hours_today", 7)
    df["usage_baseline"] = df.groupby("asset_id")["usage_hours_today"].transform(
        lambda s: s.expanding(min_periods=30).mean().shift(1)
    )
    df["usage_ratio_7d"] = df["usage_mean_7d"] / df["usage_baseline"].clip(lower=0.1)

    # Trends: last 7 days compared with the last 30 days.
    df["temp_change_30d"] = _roll_mean(df, "temperature_c", 7) - _roll_mean(df, "temperature_c", 30)
    df["vib_change_30d"] = _roll_mean(df, "vibration_mm_s", 7) - _roll_mean(df, "vibration_mm_s", 30)

    # Errors: recent average and whether they are increasing.
    df["error_mean_7d"] = _roll_mean(df, "error_count_daily", 7)
    df["error_mean_30d"] = _roll_mean(df, "error_count_daily", 30)
    df["error_increase"] = df["error_mean_7d"] - df["error_mean_30d"]

    # Maintenance: how far past (or before) the planned service interval.
    df["service_overdue_days"] = df["days_since_last_service"] - df["service_interval_days"]
    df["service_interval_ratio"] = df["days_since_last_service"] / df["service_interval_days"]

    install_date = pd.to_datetime(df["install_year"].astype(str) + "-01-01")
    df["asset_age_years"] = (df["date"] - install_date).dt.days / 365.25

    for asset_type in fs.ASSET_TYPES:
        df["type_" + asset_type.replace(" ", "_")] = (df["asset_type"] == asset_type).astype(int)

    return df[ID_COLUMNS + CONTEXT_COLUMNS + FEATURE_COLUMNS]


def add_target(df: pd.DataFrame, events: pd.DataFrame, window: int = 30) -> pd.Series:
    """1 if the asset has a failure within `window` days AFTER the reading date (strictly after)."""
    epoch = pd.Timestamp("2000-01-01")
    fails = events[events["event_type"] == "failure"]
    target = pd.Series(0, index=df.index, dtype=int)
    for asset_id, idx in df.groupby("asset_id").groups.items():
        days = (df.loc[idx, "date"] - epoch).dt.days.to_numpy()
        f = np.sort((fails.loc[fails["asset_id"] == asset_id, "date"] - epoch).dt.days.to_numpy())
        if len(f) == 0:
            continue
        pos = np.searchsorted(f, days, side="right")  # first failure strictly after the day
        has_next = pos < len(f)
        gap = f[np.minimum(pos, len(f) - 1)] - days
        target.loc[idx] = (has_next & (gap > 0) & (gap <= window)).astype(int)
    return target


def assign_split(dates: pd.Series) -> pd.Series:
    """train / val / test by date. Rows in the gaps between periods are labelled 'gap'."""
    split = pd.Series("gap", index=dates.index, dtype=object)
    split[dates <= pd.Timestamp(config.TRAIN_END)] = "train"
    split[(dates >= pd.Timestamp(config.VAL_START)) & (dates <= pd.Timestamp(config.VAL_END))] = "val"
    split[dates >= pd.Timestamp(config.TEST_START)] = "test"
    return split
