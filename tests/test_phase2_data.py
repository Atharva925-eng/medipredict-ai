"""
Automated checks for the Phase 2 output.
Run from the project root:  python -m pytest tests -v
"""

import pandas as pd
import pytest

from ml.src import config


@pytest.fixture(scope="module")
def df():
    assert config.LABELED_FILE.exists(), "Run scripts 01 and 02 first."
    return pd.read_csv(config.LABELED_FILE, parse_dates=["date"])


def test_required_columns(df):
    needed = {
        "asset_id", "date", "department", "model_type", "install_year",
        "asset_age_years", "cumulative_operating_hours", "days_since_last_service",
        config.TARGET_COLUMN,
    } | set(config.SENSOR_COLUMNS)
    assert needed.issubset(df.columns)


def test_no_missing_values(df):
    assert df.isna().sum().sum() == 0


def test_no_duplicate_asset_days(df):
    assert not df.duplicated(subset=["asset_id", "date"]).any()


def test_values_in_valid_ranges(df):
    for col, (lo, hi) in config.VALID_RANGES.items():
        assert df[col].between(lo, hi).all(), f"{col} has out-of-range values"


def test_target_is_binary_with_both_classes(df):
    assert set(df[config.TARGET_COLUMN].unique()) == {0, 1}


def test_positive_rate_is_reasonable(df):
    rate = df[config.TARGET_COLUMN].mean()
    assert 0.02 <= rate <= 0.30, f"Positive rate {rate:.1%} is outside 2%-30%"


def test_last_window_removed(df):
    raw_last = pd.read_csv(config.RAW_READINGS_FILE, usecols=["date"], parse_dates=["date"])["date"].max()
    cutoff = raw_last - pd.Timedelta(days=config.PREDICTION_WINDOW_DAYS)
    assert df["date"].max() <= cutoff


def test_labels_match_failure_events(df):
    """Independent re-check of the target using the raw event log."""
    events = pd.read_csv(config.RAW_EVENTS_FILE, parse_dates=["date"])
    failures = events[events["event_type"] == "failure"]
    sample = df.sample(n=300, random_state=1)
    for _, row in sample.iterrows():
        f = failures[failures["asset_id"] == row["asset_id"]]["date"]
        window_end = row["date"] + pd.Timedelta(days=config.PREDICTION_WINDOW_DAYS)
        expected = int(((f > row["date"]) & (f <= window_end)).any())
        assert row[config.TARGET_COLUMN] == expected
