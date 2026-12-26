"""
Checks for Stage C features, labels, split and the saved model.
Run from the project root:  python -m pytest tests -v
"""

import json

import joblib
import pandas as pd
import pytest

from ml.src import config
from ml.src.features import FEATURE_COLUMNS, build_features

T = config.TARGET_COLUMN


@pytest.fixture(scope="module")
def feats():
    assert config.PROCESSED_TRAIN_FEATURES.exists(), "Run 05_build_features.py first."
    return pd.read_csv(config.PROCESSED_TRAIN_FEATURES, parse_dates=["date"])


def test_features_have_no_missing_values(feats):
    assert feats[FEATURE_COLUMNS].isna().sum().sum() == 0


def test_no_leaky_or_non_risk_columns_in_features():
    banned = ["failure", "target", "criticality", "asset_id", "date"]
    for col in FEATURE_COLUMNS:
        assert not any(b in col for b in banned), f"Suspicious feature: {col}"
    assert T not in FEATURE_COLUMNS


def test_splits_are_ordered_with_gaps(feats):
    gap = config.PREDICTION_WINDOW_DAYS
    tr = feats[feats["split"] == "train"]["date"]
    va = feats[feats["split"] == "val"]["date"]
    te = feats[feats["split"] == "test"]["date"]
    assert set(feats["split"]) == {"train", "val", "test"}
    assert (va.min() - tr.max()).days > gap
    assert (te.min() - va.max()).days > gap


def test_each_split_has_both_classes(feats):
    for name in ["train", "val", "test"]:
        assert set(feats[feats["split"] == name][T]) == {0, 1}


def test_target_matches_failure_events(feats):
    events = pd.read_csv(config.TRAIN_EVENTS_FILE, parse_dates=["date"])
    failures = events[events["event_type"] == "failure"]
    for _, row in feats.sample(n=300, random_state=3).iterrows():
        f = failures[failures["asset_id"] == row["asset_id"]]["date"]
        end = row["date"] + pd.Timedelta(days=config.PREDICTION_WINDOW_DAYS)
        assert row[T] == int(((f > row["date"]) & (f <= end)).any())


def test_features_use_only_past_data():
    assets = pd.read_csv(config.DEMO_ASSETS_FILE)
    readings = pd.read_csv(config.DEMO_READINGS_FILE, parse_dates=["date"])
    one = readings[readings["asset_id"] == "VENT-01"].copy()
    cut = pd.Timestamp("2025-06-30")
    original = build_features(one, assets)

    changed = one.copy()
    later = changed["date"] > cut
    for col in ["usage_hours_today", "temperature_c", "vibration_mm_s",
                "error_count_daily", "days_since_last_service"]:
        changed.loc[later, col] = changed.loc[later, col] * 3
    altered = build_features(changed, assets)

    a = original[original["date"] <= cut].reset_index(drop=True)
    b = altered[altered["date"] <= cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(a[FEATURE_COLUMNS], b[FEATURE_COLUMNS])


def test_demo_features_cover_all_assets():
    assert config.PROCESSED_DEMO_FEATURES.exists(), "Run 05_build_features.py first."
    d = pd.read_csv(config.PROCESSED_DEMO_FEATURES)
    assert d["asset_id"].nunique() == 12
    assert d[FEATURE_COLUMNS].isna().sum().sum() == 0


def test_saved_model_loads_and_predicts(feats):
    assert config.MODEL_FILE.exists(), "Run 06_train_models.py first."
    bundle = joblib.load(config.MODEL_FILE)
    assert bundle["feature_columns"] == FEATURE_COLUMNS
    sample = feats[feats["split"] == "test"].head(200)
    p = bundle["model"].predict_proba(sample)[:, 1]
    assert len(p) == 200
    assert ((p >= 0) & (p <= 1)).all()
    assert 0 < bundle["threshold"] < 1
    assert "SIMULATED" in bundle["note"]


def test_saved_metrics_are_sane():
    assert config.METRICS_FILE.exists(), "Run 06_train_models.py first."
    m = json.loads(config.METRICS_FILE.read_text(encoding="utf-8"))
    assert "SIMULATED" in m["note"]
    assert m["selected_model"] in {"Logistic Regression", "Random Forest", "XGBoost"}
    assert m["test"]["roc_auc"] > 0.5
