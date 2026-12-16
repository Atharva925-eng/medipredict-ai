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
