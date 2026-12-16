"""
Checks that Phase 3 produced its outputs.
Run from the project root:  python -m pytest tests -v
"""

from ml.src import config

EXPECTED_FIGURES = [
    "03_class_balance.png",
    "03_feature_distributions.png",
    "03_correlation_heatmap.png",
    "03_positive_rate_over_time.png",
    "03_rate_by_feature_bins.png",
    "03_asset_timeline.png",
]


def test_figures_exist_and_not_empty():
    for name in EXPECTED_FIGURES:
        path = config.FIGURES_DIR / name
        assert path.exists(), f"Missing figure: {name}"
        assert path.stat().st_size > 5_000, f"Figure looks empty: {name}"


def test_report_exists_and_mentions_synthetic():
    assert config.EDA_REPORT_FILE.exists(), "Run 03_eda.py first."
    text = config.EDA_REPORT_FILE.read_text(encoding="utf-8")
    assert "SYNTHETIC" in text
    assert "Class balance" in text


def test_eda_fraction_is_valid():
    assert 0.3 <= config.EDA_FRACTION < 1.0
