"""
Step 2 of Phase 2: clean the raw data and create the prediction target.

Target: failure_within_30d = 1 if the asset has a failure in the 30 days AFTER
the reading date (strictly after, so the reading day itself does not count).

Run from the project root:
    python ml/scripts/02_preprocess_data.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd

from ml.src import config

report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def main() -> None:
    for f in (config.RAW_READINGS_FILE, config.RAW_ASSETS_FILE, config.RAW_EVENTS_FILE):
        if not f.exists():
            sys.exit(f"Missing {f}. Run 01_generate_synthetic_data.py first.")

    readings = pd.read_csv(config.RAW_READINGS_FILE, parse_dates=["date"])
    assets = pd.read_csv(config.RAW_ASSETS_FILE)
    events = pd.read_csv(config.RAW_EVENTS_FILE, parse_dates=["date"])

    log("MediPredict AI - Phase 2 preprocessing report")
    log("(Data is SYNTHETIC. Not real hospital data.)")
    log("=" * 55)
    log(f"Raw reading rows: {len(readings)}")

    # 1. Duplicates
    n_dup = int(readings.duplicated(subset=["asset_id", "date"]).sum())
    readings = readings.drop_duplicates(subset=["asset_id", "date"], keep="first")
    log(f"1. Duplicate rows removed: {n_dup}")

    # 2. Impossible values become missing
    log("2. Out-of-range values set to missing:")
    for col, (lo, hi) in config.VALID_RANGES.items():
        bad = (readings[col] < lo) | (readings[col] > hi)
        log(f"   {col:<26} {int(bad.sum())}")
        readings.loc[bad, col] = np.nan

    # 3. Sort by asset and time (needed before any time-based step)
    readings = readings.sort_values(["asset_id", "date"]).reset_index(drop=True)

    # 4. Fill short gaps using ONLY past values (forward fill, max 3 rows).
    #    Filling from the future would leak information, so we never do that.
    missing_before = int(readings[config.SENSOR_COLUMNS].isna().sum().sum())
    readings[config.SENSOR_COLUMNS] = readings.groupby("asset_id")[
        config.SENSOR_COLUMNS
    ].ffill(limit=3)
    missing_after = int(readings[config.SENSOR_COLUMNS].isna().sum().sum())
    log(f"4. Missing sensor values: {missing_before} -> {missing_after} after forward fill")

    n_before = len(readings)
    readings = readings.dropna(subset=config.SENSOR_COLUMNS).reset_index(drop=True)
    log(f"   Rows dropped because values were still missing: {n_before - len(readings)}")

    # 5. Add static asset information and asset age
    df = readings.merge(assets, on="asset_id", how="left")
    install_date = pd.to_datetime(df["install_year"].astype(str) + "-01-01")
    df["asset_age_years"] = ((df["date"] - install_date).dt.days / 365.25).round(2)
    log(f"5. Asset info merged. Asset age added. Rows: {len(df)}")

    config.DATA_INTERIM.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.CLEAN_FILE, index=False)
    log(f"   Saved cleaned data: {config.CLEAN_FILE}")

    # 6. Create the target from the failure event log
    window = config.PREDICTION_WINDOW_DAYS
    failures = events.loc[events["event_type"] == "failure", ["asset_id", "date"]].copy()
    failures = failures.rename(columns={"date": "failure_key"})
    failures["next_failure_date"] = failures["failure_key"]
    failures = failures.sort_values("failure_key")

    df = df.sort_values("date").reset_index(drop=True)
    df = pd.merge_asof(
        df,
        failures,
        left_on="date",
        right_on="failure_key",
        by="asset_id",
        direction="forward",
        allow_exact_matches=False,  # failure must be AFTER the reading date
    )
    days_to_failure = (df["next_failure_date"] - df["date"]).dt.days
    df[config.TARGET_COLUMN] = ((days_to_failure > 0) & (days_to_failure <= window)).astype(int)

    # 7. Remove the last 30 days: we cannot know if a failure happens after the data ends.
    last_date = df["date"].max()
    cutoff = last_date - pd.Timedelta(days=window)
    n_before = len(df)
    df = df[df["date"] <= cutoff].copy()
    log(f"6. Target '{config.TARGET_COLUMN}' created (window = {window} days)")
    log(f"7. Rows removed from last {window} days (unknown future): {n_before - len(df)}")
    log(f"   Last usable date: {cutoff.date()}")

    # 8. Drop helper columns. They contain the answer and must never be features.
    df = df.drop(columns=["failure_key", "next_failure_date", "serial_number"])
    df = df.sort_values(["date", "asset_id"]).reset_index(drop=True)

    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.LABELED_FILE, index=False)

    rate = df[config.TARGET_COLUMN].mean()
    log("=" * 55)
    log(f"Final rows            : {len(df)}")
    log(f"Assets                : {df['asset_id'].nunique()}")
    log(f"Date range            : {df['date'].min().date()} to {df['date'].max().date()}")
    log(f"Positive rows (fail<=30d): {int(df[config.TARGET_COLUMN].sum())} ({rate:.1%})")
    log("Positive rate by department:")
    for dept, val in df.groupby("department")[config.TARGET_COLUMN].mean().items():
        log(f"   {dept:<20} {val:.1%}")
    log(f"Saved: {config.LABELED_FILE}")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"Report saved: {config.REPORT_FILE}")


if __name__ == "__main__":
    main()
