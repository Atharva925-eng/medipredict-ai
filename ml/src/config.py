"""
Central settings for the MediPredict AI machine learning code.
Every script imports its paths and constants from here.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_RAW = PROJECT_ROOT / "ml" / "data" / "raw"
DATA_INTERIM = PROJECT_ROOT / "ml" / "data" / "interim"
DATA_PROCESSED = PROJECT_ROOT / "ml" / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "ml" / "reports"

# ----- Synthetic data settings -----
RANDOM_SEED = 42
N_ASSETS = 60
START_DATE = "2024-01-01"
N_DAYS = 900

# ----- Prediction target -----
PREDICTION_WINDOW_DAYS = 30
TARGET_COLUMN = "failure_within_30d"

# ----- File locations -----
RAW_ASSETS_FILE = DATA_RAW / "ventilator_assets.csv"
RAW_READINGS_FILE = DATA_RAW / "ventilator_daily_readings.csv"
RAW_EVENTS_FILE = DATA_RAW / "ventilator_events.csv"
CLEAN_FILE = DATA_INTERIM / "ventilator_clean.csv"
LABELED_FILE = DATA_PROCESSED / "ventilator_labeled.csv"
REPORT_FILE = REPORTS_DIR / "phase2_preprocessing_report.txt"

# ----- Columns -----
SENSOR_COLUMNS = [
    "motor_temp_c",
    "vibration_mm_s",
    "error_count_7d",
    "ambient_humidity_pct",
    "filter_pressure_drop_kpa",
]

# Physically plausible (min, max) values. Anything outside is a sensor glitch.
VALID_RANGES = {
    "operating_hours_today": (0, 24),
    "motor_temp_c": (10, 120),
    "vibration_mm_s": (0, 30),
    "error_count_7d": (0, 200),
    "ambient_humidity_pct": (0, 100),
    "filter_pressure_drop_kpa": (0, 10),
}

# ----- Phase 3 (EDA) -----
# EDA only uses the earliest 70% of dates. The rest is kept unseen for final testing.
EDA_FRACTION = 0.70
FIGURES_DIR = REPORTS_DIR / "figures"
EDA_REPORT_FILE = REPORTS_DIR / "phase3_eda_report.txt"

# ----- Stage B (simulated fleet) -----
SIM_DIR = PROJECT_ROOT / "ml" / "data" / "simulated"
FLEET_START_DATE = "2024-01-01"
FLEET_N_DAYS = 1090  # last day = 2026-12-25
FLEET_SEED_TRAIN = 101
FLEET_SEED_DEMO = 202

TRAIN_ASSETS_FILE = SIM_DIR / "train_fleet_assets.csv"
TRAIN_READINGS_FILE = SIM_DIR / "train_fleet_readings.csv"
TRAIN_EVENTS_FILE = SIM_DIR / "train_fleet_events.csv"
DEMO_ASSETS_FILE = SIM_DIR / "demo_fleet_assets.csv"
DEMO_READINGS_FILE = SIM_DIR / "demo_fleet_readings.csv"
DEMO_EVENTS_FILE = SIM_DIR / "demo_fleet_events.csv"

FLEET_VALID_RANGES = {
    "usage_hours_today": (0, 24),
    "temperature_c": (0, 130),
    "vibration_mm_s": (0, 30),
    "error_count_daily": (0, 200),
    "ambient_humidity_pct": (0, 100),
}

# ----- Stage C (features and model) -----
PROCESSED_TRAIN_FEATURES = DATA_PROCESSED / "train_fleet_features.csv"
PROCESSED_DEMO_FEATURES = DATA_PROCESSED / "demo_fleet_features.csv"
MODELS_DIR = PROJECT_ROOT / "ml" / "models"
MODEL_FILE = MODELS_DIR / "risk_model.joblib"
METRICS_FILE = REPORTS_DIR / "stageC_metrics.json"
FEATURE_REPORT_FILE = REPORTS_DIR / "stageC_features_report.txt"
MODEL_REPORT_FILE = REPORTS_DIR / "stageC_model_report.txt"

WARMUP_DAYS = 30  # first rows of each asset lack enough history for rolling features

# Date-based split. Gaps equal the 30-day prediction window so labels never overlap.
TRAIN_END = "2025-08-31"
VAL_START = "2025-10-01"
VAL_END = "2026-03-31"
TEST_START = "2026-05-01"

# ----- Stage C2 (feature improvement) -----
PROCESSED_TRAIN_FEATURES_V2 = DATA_PROCESSED / "train_fleet_features_v2.csv"
PROCESSED_DEMO_FEATURES_V2 = DATA_PROCESSED / "demo_fleet_features_v2.csv"
MODEL_V2_FILE = MODELS_DIR / "risk_model_v2.joblib"
METRICS_V2_FILE = REPORTS_DIR / "stageC2_metrics.json"
C2_REPORT_FILE = REPORTS_DIR / "stageC2_report.txt"

# ----- Stage D (explainable alerts) -----
# Risk levels are relative to the model's alert threshold:
#   Low    : probability below the threshold
#   Medium : from 1 x the threshold up to RISK_HIGH_MULTIPLE x the threshold
#   High   : RISK_HIGH_MULTIPLE x the threshold or more
RISK_HIGH_MULTIPLE = 2.0
DEMO_ALERTS_FILE = DATA_PROCESSED / "demo_fleet_alerts.json"
DEMO_RISK_HISTORY_FILE = DATA_PROCESSED / "demo_fleet_risk_history.csv"
D_REPORT_FILE = REPORTS_DIR / "stageD_report.txt"
