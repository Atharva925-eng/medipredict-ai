"""
Stage C, step 1: build features and the 30-day failure target.

Training fleet -> labelled rows split by date (train / val / test, with gaps).
Demo fleet     -> features only (no labels are needed to score it).

All data is SIMULATED.

Run from the project root:
    python ml/scripts/05_build_features.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd

from ml.src import config
from ml.src.features import FEATURE_COLUMNS, add_target, assign_split, build_features

T = config.TARGET_COLUMN
report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def main() -> None:
    needed = [
        config.TRAIN_ASSETS_FILE, config.TRAIN_READINGS_FILE, config.TRAIN_EVENTS_FILE,
        config.DEMO_ASSETS_FILE, config.DEMO_READINGS_FILE,
    ]
    for f in needed:
        if not f.exists():
            sys.exit(f"Missing {f}. Run ml/scripts/04_generate_fleet_data.py first.")

    window = config.PREDICTION_WINDOW_DAYS
    log("MediPredict AI - Stage C feature report")
    log("(Data is SIMULATED. Not real hospital data.)")
    log("=" * 60)

    # ---------------- training fleet ----------------
    assets = pd.read_csv(config.TRAIN_ASSETS_FILE)
    readings = pd.read_csv(config.TRAIN_READINGS_FILE, parse_dates=["date"])
    events = pd.read_csv(config.TRAIN_EVENTS_FILE, parse_dates=["date"])

    feats = build_features(readings, assets)
    log(f"Training fleet reading rows        : {len(feats):,}")

    before = len(feats)
    feats = feats.dropna(subset=FEATURE_COLUMNS).reset_index(drop=True)
    log(f"Warm-up rows dropped (short history): {before - len(feats):,}")

    feats[T] = add_target(feats, events, window)

    cutoff = readings["date"].max() - pd.Timedelta(days=window)
    before = len(feats)
    feats = feats[feats["date"] <= cutoff].copy()
    log(f"Last {window} days removed (label unknown): {before - len(feats):,}   (last usable date {cutoff.date()})")

    feats["split"] = assign_split(feats["date"])
    n_gap = int((feats["split"] == "gap").sum())
    feats = feats[feats["split"] != "gap"].reset_index(drop=True)
    log(f"Rows inside the {window}-day gaps removed    : {n_gap:,}")

    log("\nSplit summary (split by DATE, never random):")
    log(f"  {'split':<6} {'rows':>8} {'assets':>7} {'positives':>10} {'rate':>7}   date range")
    for name in ["train", "val", "test"]:
        s = feats[feats["split"] == name]
        log(
            f"  {name:<6} {len(s):>8,} {s['asset_id'].nunique():>7} {int(s[T].sum()):>10,} "
            f"{s[T].mean():>7.1%}   {s['date'].min().date()} to {s['date'].max().date()}"
        )
        if int(s[T].sum()) < 100:
            log(f"  WARNING: very few positive rows in '{name}'. Tell your mentor before continuing.")

    log("\nPositive rate by asset type (all splits):")
    for k, v in feats.groupby("asset_type")[T].mean().sort_values(ascending=False).items():
        log(f"  {k:<26} {v:.1%}")

    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    feats.to_csv(config.PROCESSED_TRAIN_FEATURES, index=False)
    log(f"\nSaved: {config.PROCESSED_TRAIN_FEATURES}")

    # ---------------- demo fleet ----------------
    d_assets = pd.read_csv(config.DEMO_ASSETS_FILE)
    d_readings = pd.read_csv(config.DEMO_READINGS_FILE, parse_dates=["date"])
    d_feats = build_features(d_readings, d_assets).dropna(subset=FEATURE_COLUMNS).reset_index(drop=True)
    d_feats.to_csv(config.PROCESSED_DEMO_FEATURES, index=False)
    log(f"Demo fleet feature rows: {len(d_feats):,} for {d_feats['asset_id'].nunique()} assets")
    log(f"Saved: {config.PROCESSED_DEMO_FEATURES}")

    log("\nDemo fleet, latest day (what the model will see for each asset):")
    log(f"  {'asset':<8} {'date':<11} {'usage_ratio_7d':>14} {'error_increase':>15} {'overdue_days':>13}")
    latest = d_feats.sort_values("date").groupby("asset_id").tail(1).sort_values("asset_id")
    for _, r in latest.iterrows():
        log(
            f"  {r['asset_id']:<8} {str(r['date'].date()):<11} {r['usage_ratio_7d']:>14.2f} "
            f"{r['error_increase']:>15.2f} {r['service_overdue_days']:>13.0f}"
        )

    log("\nLeakage safeguards:")
    log("* Every feature uses only data on or before the reading date.")
    log("* The target is built from the event log and looks strictly AFTER the reading date.")
    log(f"* {window}-day gaps separate train, validation and test; the last {window} days are removed.")
    log("* Criticality is NOT a model feature (it is used for ranking later).")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.FEATURE_REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nReport saved: {config.FEATURE_REPORT_FILE}")


if __name__ == "__main__":
    main()
