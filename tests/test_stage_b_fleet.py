"""
Checks for the Stage B simulated fleet.
Run from the project root:  python -m pytest tests -v
"""

import pandas as pd
import pytest

from ml.src import config
from ml.src import fleet_spec as fs

KNOWN_EVENTS = {"preventive_service", "failure", "corrective_repair"}


def _load(files):
    for f in files:
        assert f.exists(), "Run: python ml/scripts/04_generate_fleet_data.py first."
    return (
        pd.read_csv(files[0]),
        pd.read_csv(files[1], parse_dates=["date"]),
        pd.read_csv(files[2], parse_dates=["date"]),
    )


@pytest.fixture(scope="module")
def demo():
    return _load((config.DEMO_ASSETS_FILE, config.DEMO_READINGS_FILE, config.DEMO_EVENTS_FILE))


@pytest.fixture(scope="module")
def train():
    return _load((config.TRAIN_ASSETS_FILE, config.TRAIN_READINGS_FILE, config.TRAIN_EVENTS_FILE))


def test_demo_fleet_composition(demo):
    assets = demo[0]
    assert len(assets) == 12
    assert assets["asset_type"].value_counts().to_dict() == {
        "Ventilator": 6,
        "Generator": 2,
        "UPS": 2,
        "HVAC Air Handling Unit": 1,
        "Medical Gas Compressor": 1,
    }


def test_asset_ids_unique_and_not_shared(demo, train):
    d, t = demo[0]["asset_id"], train[0]["asset_id"]
    assert d.is_unique and t.is_unique
    assert set(d).isdisjoint(set(t))


def test_criticality_matches_rule(demo, train):
    for assets, _, _ in (demo, train):
        assert assets["criticality"].isin([1, 2, 3]).all()
        for _, r in assets.iterrows():
            assert r["criticality"] == fs.criticality_for(r["asset_type"], r["area"])


def test_areas_are_known(demo, train):
    for assets, _, _ in (demo, train):
        assert set(assets["area"]).issubset(set(fs.AREAS))


def test_service_interval_matches_spec(demo, train):
    for assets, _, _ in (demo, train):
        for _, r in assets.iterrows():
            assert r["service_interval_days"] == fs.ASSET_TYPES[r["asset_type"]]["service_interval"]


def test_readings_are_clean(demo, train):
    for assets, readings, _ in (demo, train):
        assert readings.isna().sum().sum() == 0
        assert not readings.duplicated(subset=["asset_id", "date"]).any()
        assert set(readings["asset_id"]).issubset(set(assets["asset_id"]))


def test_values_in_valid_ranges(demo, train):
    for _, readings, _ in (demo, train):
        for col, (lo, hi) in config.FLEET_VALID_RANGES.items():
            assert readings[col].between(lo, hi).all(), f"{col} out of range"


def test_demo_assets_have_enough_history(demo):
    counts = demo[1].groupby("asset_id").size()
    assert len(counts) == 12
    assert (counts >= 900).all()


def test_dates_cover_expected_period(demo, train):
    start = pd.Timestamp(config.FLEET_START_DATE)
    end = start + pd.Timedelta(days=config.FLEET_N_DAYS - 1)
    for _, readings, _ in (demo, train):
        assert readings["date"].min() == start
        assert end - pd.Timedelta(days=7) <= readings["date"].max() <= end


def test_train_fleet_composition(train):
    assets = train[0]
    assert len(assets) == 60
    assert assets["asset_type"].value_counts().to_dict() == fs.TRAIN_FLEET_COUNTS


def test_train_fleet_has_failures_for_every_type(train):
    assets, _, events = train
    fails = events[events["event_type"] == "failure"].merge(
        assets[["asset_id", "asset_type"]], on="asset_id"
    )
    assert len(fails) >= 30
    assert set(fails["asset_type"]) == set(fs.TRAIN_FLEET_COUNTS)


def test_events_use_known_types(demo, train):
    for _, _, events in (demo, train):
        assert set(events["event_type"]).issubset(KNOWN_EVENTS)
