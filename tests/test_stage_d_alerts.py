"""
Checks for Stage D (SHAP explanations, risk levels, alerts).
Run from the project root:  python -m pytest tests -v
"""

import json

import joblib
import pandas as pd
import pytest

from ml.src import config
from ml.src.explain import (
    FEATURE_GROUPS,
    MAX_DRIVERS,
    MIN_DRIVER,
    RiskExplainer,
    load_guidance,
    risk_level,
)

LEVELS = {"Low", "Medium", "High"}


@pytest.fixture(scope="module")
def feats():
    assert config.PROCESSED_TRAIN_FEATURES_V2.exists(), "Run Stage C2 first."
    return pd.read_csv(config.PROCESSED_TRAIN_FEATURES_V2, parse_dates=["date"])


@pytest.fixture(scope="module")
def explainer(feats):
    bundle = joblib.load(config.MODEL_V2_FILE)
    background = feats[feats["split"] == "train"].sample(n=2000, random_state=config.RANDOM_SEED)
    return RiskExplainer(bundle, background)


@pytest.fixture(scope="module")
def sample(feats):
    return feats[feats["split"] == "val"].sample(n=300, random_state=5).reset_index(drop=True)


def test_guidance_has_a_fallback_for_every_group():
    guidance = load_guidance()
    for group in FEATURE_GROUPS:
        if group == "asset_type":
            continue
        text, source = guidance[("*", group)]
        assert isinstance(text, str) and text.strip()
        assert isinstance(source, str) and source.strip()


def test_risk_level_boundaries():
    t = 0.15
    assert risk_level(0.149, t) == "Low"
    assert risk_level(0.15, t) == "Medium"
    assert risk_level(0.15 * config.RISK_HIGH_MULTIPLE - 0.001, t) == "Medium"
    assert risk_level(0.15 * config.RISK_HIGH_MULTIPLE, t) == "High"


def test_every_model_feature_belongs_to_a_group(explainer):
    covered = {c for cols in explainer.groups.values() for c in cols}
    assert set(explainer.cols) == covered


def test_shap_values_add_up_to_model_output(explainer, sample):
    assert explainer.check_additivity(sample) < 1e-5


def test_sentences_match_the_data(explainer, sample):
    alerts = explainer.explain(sample)
    for a, (_, r) in zip(alerts, sample.iterrows()):
        t = a["explanation"]
        if "maintenance is overdue by" in t:
            assert r["service_overdue_days"] > 0
        if "above its usual range" in t:
            assert r["usage_ratio_7d"] > 1.05
        if "errors increased" in t:
            assert r["error_increase"] > 0.05
        if "vibration is above this asset's normal level" in t:
            assert r["vib_vs_baseline"] > 0.05
        if "temperature is above this asset's normal level" in t:
            assert r["temp_vs_baseline"] > 0.5


def test_driver_rules(explainer, sample):
    for a in explainer.explain(sample):
        assert a["risk_level"] in LEVELS
        assert a["risk_level"] == risk_level(a["risk_probability"], explainer.threshold)
        assert len(a["drivers"]) <= MAX_DRIVERS
        for d in a["drivers"]:
            assert d["group"] != "asset_type"
            assert d["contribution_log_odds"] >= MIN_DRIVER - 1e-9
            assert d["recommended_check"]["text"]


def test_demo_alerts_file():
    assert config.DEMO_ALERTS_FILE.exists(), "Run 08_explain_alerts.py first."
    data = json.loads(config.DEMO_ALERTS_FILE.read_text(encoding="utf-8"))
    assert "SIMULATED" in data["note"]
    alerts = data["alerts"]
    assert len(alerts) == 12 and len({a["asset_id"] for a in alerts}) == 12
    for a in alerts:
        assert 0 <= a["risk_probability"] <= 1
        assert a["risk_level"] in LEVELS
        assert a["explanation"].startswith(a["risk_level"])
        assert "disclaimer" in a and a["criticality"] in (1, 2, 3)


def test_demo_risk_history_file():
    assert config.DEMO_RISK_HISTORY_FILE.exists(), "Run 08_explain_alerts.py first."
    h = pd.read_csv(config.DEMO_RISK_HISTORY_FILE)
    assert list(h.columns) == ["asset_id", "date", "risk_probability", "risk_level"]
    assert h["asset_id"].nunique() == 12
    assert h["risk_probability"].between(0, 1).all()
    assert set(h["risk_level"]).issubset(LEVELS)
