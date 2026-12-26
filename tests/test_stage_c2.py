"""
Checks for Stage C2 (improved features and the v2 model).
Run from the project root:  python -m pytest tests -v
"""

import json

import joblib
import pandas as pd
import pytest

from ml.src import config
from ml.src.features_v2 import FEATURE_COLUMNS_V2, FEATURE_SETS, RETURN_CAP, build_features_v2

T = config.TARGET_COLUMN


@pytest.fixture(scope="module")
def feats():
    assert config.PROCESSED_TRAIN_FEATURES_V2.exists(), "Run 07_improve_features.py first."
    return pd.read_csv(config.PROCESSED_TRAIN_FEATURES_V2, parse_dates=["date"])


def test_v2_features_have_no_missing_values(feats):
    assert feats[FEATURE_COLUMNS_V2].isna().sum().sum() == 0


def test_same_rows_as_stage_c(feats):
    old = pd.read_csv(config.PROCESSED_TRAIN_FEATURES, parse_dates=["date"])
    assert set(zip(old["asset_id"], old["date"])) == set(zip(feats["asset_id"], feats["date"]))


def test_no_leaky_names_in_v2_features():
    banned = ["failure", "target", "criticality", "asset_id", "date"]
    for col in FEATURE_COLUMNS_V2:
        assert not any(b in col for b in banned), f"Suspicious feature: {col}"
    assert T not in FEATURE_COLUMNS_V2


def test_new_features_use_only_past_data():
    assets = pd.read_csv(config.DEMO_ASSETS_FILE)
    readings = pd.read_csv(config.DEMO_READINGS_FILE, parse_dates=["date"])
    one = readings[readings["asset_id"] == "VENT-01"].copy()
    cut = pd.Timestamp("2025-06-30")
    original = build_features_v2(one, assets)

    changed = one.copy()
    later = changed["date"] > cut
    for col in ["usage_hours_today", "temperature_c", "vibration_mm_s",
                "error_count_daily", "days_since_last_service"]:
        changed.loc[later, col] = changed.loc[later, col] * 3
    altered = build_features_v2(changed, assets)

    a = original[original["date"] <= cut].reset_index(drop=True)
    b = altered[altered["date"] <= cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(a[FEATURE_COLUMNS_V2], b[FEATURE_COLUMNS_V2])


def test_days_since_return_is_bounded(feats):
    assert feats["days_since_return"].between(1, RETURN_CAP).all()


def test_demo_v2_features_cover_all_assets():
    assert config.PROCESSED_DEMO_FEATURES_V2.exists(), "Run 07_improve_features.py first."
    d = pd.read_csv(config.PROCESSED_DEMO_FEATURES_V2)
    assert d["asset_id"].nunique() == 12
    assert d[FEATURE_COLUMNS_V2].isna().sum().sum() == 0


def test_saved_v2_model_loads_and_predicts(feats):
    assert config.MODEL_V2_FILE.exists(), "Run 07_improve_features.py first."
    bundle = joblib.load(config.MODEL_V2_FILE)
    assert set(bundle["feature_columns"]).issubset(feats.columns)
    assert bundle["feature_set"] in FEATURE_SETS
    sample = feats[feats["split"] == "test"].head(200)
    p = bundle["model"].predict_proba(sample)[:, 1]
    assert len(p) == 200 and ((p >= 0) & (p <= 1)).all()
    assert 0 < bundle["threshold"] < 1
    assert "SIMULATED" in bundle["note"]


def test_v2_metrics_file_is_sane():
    assert config.METRICS_V2_FILE.exists(), "Run 07_improve_features.py first."
    m = json.loads(config.METRICS_V2_FILE.read_text(encoding="utf-8"))
    assert "SIMULATED" in m["note"]
    assert m["selected_feature_set"] in FEATURE_SETS
    assert len(m["validation_results"]) == 12
    assert m["test"]["roc_auc"] > 0.5
