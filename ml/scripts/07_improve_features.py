"""
Stage C2: try improved features and compare them on VALIDATION only.

  1. Build v2 features and the same labels/splits as Stage C.
  2. Train 4 feature sets x 3 models on the TRAIN period.
  3. Compare on VALIDATION (PR-AUC) and pick the best combination.
  4. Calibrate the winner and choose its threshold on VALIDATION.
  5. Score the TEST period once.

All data is SIMULATED, so these metrics are NOT real-world accuracy.

Run from the project root:
    python ml/scripts/07_improve_features.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.src import config
from ml.src.features import add_target, assign_split
from ml.src.features_v2 import FEATURE_COLUMNS_V2, FEATURE_SETS, build_features_v2
from ml.src.modeling import PlattCalibratedModel, best_f1_threshold, evaluate, rank_metrics

T = config.TARGET_COLUMN
REFERENCE = ("A: current (19)", "Logistic Regression")  # the Stage C model
report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def make_models():
    return {
        "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=20, n_jobs=-1, random_state=config.RANDOM_SEED
        ),
        "XGBoost": XGBClassifier(
            n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
            colsample_bytree=0.8, eval_metric="logloss", n_jobs=-1,
            random_state=config.RANDOM_SEED,
        ),
    }


def top_features(model, cols, k=8):
    if hasattr(model, "named_steps"):
        weights = np.abs(model.named_steps["logisticregression"].coef_[0])
        kind = "absolute standardized coefficient"
    else:
        weights = model.feature_importances_
        kind = "importance"
    order = np.argsort(weights)[::-1][:k]
    return kind, [(cols[i], float(weights[i])) for i in order]


def prepare_training_rows():
    assets = pd.read_csv(config.TRAIN_ASSETS_FILE)
    readings = pd.read_csv(config.TRAIN_READINGS_FILE, parse_dates=["date"])
    events = pd.read_csv(config.TRAIN_EVENTS_FILE, parse_dates=["date"])
    window = config.PREDICTION_WINDOW_DAYS

    feats = build_features_v2(readings, assets)
    n_all = len(feats)
    feats = feats.dropna(subset=FEATURE_COLUMNS_V2).reset_index(drop=True)
    log(f"Warm-up rows dropped: {n_all - len(feats):,}")

    feats[T] = add_target(feats, events, window)
    cutoff = readings["date"].max() - pd.Timedelta(days=window)
    feats = feats[feats["date"] <= cutoff].copy()
    feats["split"] = assign_split(feats["date"])
    feats = feats[feats["split"] != "gap"].reset_index(drop=True)
    return feats


def main() -> None:
    needed = [config.TRAIN_ASSETS_FILE, config.TRAIN_READINGS_FILE, config.TRAIN_EVENTS_FILE,
              config.DEMO_ASSETS_FILE, config.DEMO_READINGS_FILE]
    for f in needed:
        if not f.exists():
            sys.exit(f"Missing {f}. Run the Stage B and C scripts first.")

    log("MediPredict AI - Stage C2 feature improvement report")
    log("(Data is SIMULATED. Metrics are NOT real-world accuracy.)")
    log("=" * 74)

    # ---- 1. features ----
    feats = prepare_training_rows()
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    feats.to_csv(config.PROCESSED_TRAIN_FEATURES_V2, index=False)

    if config.PROCESSED_TRAIN_FEATURES.exists():
        old = pd.read_csv(config.PROCESSED_TRAIN_FEATURES, usecols=["asset_id", "date"])
        same = set(zip(old["asset_id"], old["date"])) == set(
            zip(feats["asset_id"], feats["date"].dt.strftime("%Y-%m-%d"))
        )
        log(f"Same rows as the Stage C feature file: {same}")

    d_assets = pd.read_csv(config.DEMO_ASSETS_FILE)
    d_readings = pd.read_csv(config.DEMO_READINGS_FILE, parse_dates=["date"])
    d_feats = build_features_v2(d_readings, d_assets).dropna(subset=FEATURE_COLUMNS_V2).reset_index(drop=True)
    d_feats.to_csv(config.PROCESSED_DEMO_FEATURES_V2, index=False)
    log(f"Demo fleet v2 feature rows: {len(d_feats):,} for {d_feats['asset_id'].nunique()} assets")

    train, val, test = (feats[feats["split"] == s] for s in ["train", "val", "test"])
    y_tr, y_va, y_te = train[T], val[T], test[T]
    log(f"Rows: train {len(train):,} | validation {len(val):,} | test {len(test):,}")
    log(f"Positive rate: train {y_tr.mean():.1%} | validation {y_va.mean():.1%} | test {y_te.mean():.1%}")

    # ---- 2 and 3. compare on validation ----
    log("\n--- Feature sets x models on VALIDATION (trained on TRAIN; test not used) ---")
    log(f"  {'feature set':<28} {'model':<20} {'ROC-AUC':>8} {'PR-AUC':>8}")
    results, best = [], None
    for set_name, cols in FEATURE_SETS.items():
        for model_name, model in make_models().items():
            model.fit(train[cols], y_tr)
            p = model.predict_proba(val[cols])[:, 1]
            roc = float(roc_auc_score(y_va, p))
            pr = float(average_precision_score(y_va, p))
            results.append({"feature_set": set_name, "model": model_name, "roc_auc": roc, "pr_auc": pr})
            log(f"  {set_name:<28} {model_name:<20} {roc:>8.3f} {pr:>8.3f}")
            if best is None or pr > best["pr_auc"]:
                best = {"feature_set": set_name, "model_name": model_name, "model": model,
                        "cols": cols, "pr_auc": pr, "roc_auc": roc}

    rule = rank_metrics(y_va, val["service_interval_ratio"])
    log(f"  {'(rule: service ratio)':<28} {'':<20} {rule['roc_auc']:>8.3f} {rule['pr_auc']:>8.3f}  reference only")
    log(f"  Random guess PR-AUC = validation positive rate = {y_va.mean():.3f}")

    ref = next(r for r in results if (r["feature_set"], r["model"]) == REFERENCE)
    gain = best["pr_auc"] - ref["pr_auc"]
    log(f"\nSelected (highest validation PR-AUC): {best['feature_set']} + {best['model_name']}")
    log(f"Stage C model on validation (set A + Logistic Regression): PR-AUC {ref['pr_auc']:.3f}, ROC-AUC {ref['roc_auc']:.3f}")
    log(f"Gain in validation PR-AUC: {gain:+.3f}")
    if gain < 0.01:
        log("VERDICT: no meaningful improvement over the Stage C model on validation (gain below 0.01).")
    else:
        log("VERDICT: the selected combination improves on the Stage C model on validation.")
    log("Note: 12 combinations were compared on the same validation data, so the winner's")
    log("validation score is slightly optimistic.")

    kind, tops = top_features(best["model"], best["cols"])
    log(f"\nTop features of the selected model ({kind}):")
    for name, w in tops:
        log(f"   {name:<28} {w:.3f}")

    # ---- 4. calibrate on validation ----
    cols = best["cols"]
    cal = PlattCalibratedModel(best["model"], cols).fit_calibrator(val[cols], y_va)
    threshold, val_f1 = best_f1_threshold(y_va, cal.predict_proba(val[cols])[:, 1])
    log(f"\nCalibrated on validation. Alert threshold (best F1 on validation): {threshold:.3f} (F1 {val_f1:.3f})")

    # ---- 5. test, once ----
    p_raw = cal.predict_raw(test[cols])
    p_cal = cal.predict_proba(test[cols])[:, 1]
    m = evaluate(y_te, p_cal, threshold)
    raw_brier = float(brier_score_loss(y_te, p_raw))
    rule_test = rank_metrics(y_te, test["service_interval_ratio"])

    log("\n--- TEST period results (selected combination, scored once) ---")
    log(f"  ROC-AUC   : {m['roc_auc']:.3f}")
    log(f"  PR-AUC    : {m['pr_auc']:.3f}   (random guess = {y_te.mean():.3f})")
    log(f"  Precision : {m['precision']:.3f}")
    log(f"  Recall    : {m['recall']:.3f}")
    log(f"  F1-score  : {m['f1']:.3f}")
    log(f"  Brier     : {m['brier']:.4f} calibrated vs {raw_brier:.4f} raw (lower is better)")
    log(f"  Confusion matrix: TN {m['tn']:,}  FP {m['fp']:,}  FN {m['fn']:,}  TP {m['tp']:,}")
    log(f"  Rule baseline (service ratio only): ROC-AUC {rule_test['roc_auc']:.3f}, PR-AUC {rule_test['pr_auc']:.3f}")

    old = None
    if config.METRICS_FILE.exists():
        old = json.loads(config.METRICS_FILE.read_text(encoding="utf-8"))["test"]
        log(f"  Stage C model on test (for comparison): ROC-AUC {old['roc_auc']:.3f}, PR-AUC {old['pr_auc']:.3f}")
    log("  Caution: the test period was already scored once for the Stage C model, so these")
    log("  test numbers have been seen twice. Treat them as slightly optimistic.")

    log("\nTest results by asset type (calibrated probabilities):")
    log(f"  {'type':<26} {'rows':>7} {'pos rate':>9} {'ROC-AUC':>8}")
    for t, g in test.assign(p=p_cal).groupby("asset_type"):
        auc = f"{roc_auc_score(g[T], g['p']):.3f}" if g[T].nunique() == 2 else "n/a"
        log(f"  {t:<26} {len(g):>7,} {g[T].mean():>9.1%} {auc:>8}")

    # ---- figure ----
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(results).pivot(index="feature_set", columns="model", values="pr_auc")
    fig, ax = plt.subplots(figsize=(11, 4.8))
    table.plot(kind="bar", ax=ax, rot=15)
    ax.axhline(float(y_va.mean()), linestyle="--", color="grey", label="random guess")
    ax.set_ylabel("Validation PR-AUC")
    ax.set_title("Stage C2: feature sets x models (validation)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "07_feature_set_comparison.png", dpi=130)
    plt.close(fig)
    log("\nFigure saved: 07_feature_set_comparison.png")

    # ---- save ----
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": cal,
        "model_name": best["model_name"],
        "feature_set": best["feature_set"],
        "threshold": threshold,
        "feature_columns": cols,
        "note": "Trained on the SIMULATED training fleet. Not validated on real hospital data.",
    }
    joblib.dump(bundle, config.MODEL_V2_FILE)
    log(f"Model saved: {config.MODEL_V2_FILE}")

    metrics = {
        "note": "SIMULATED data. Not real-world accuracy.",
        "selected_model": best["model_name"],
        "selected_feature_set": best["feature_set"],
        "threshold": threshold,
        "validation_results": results,
        "validation_gain_vs_stage_c": gain,
        "test": m,
        "test_raw_brier": raw_brier,
        "rule_baseline_test": rule_test,
        "stage_c_test": old,
        "rows": {"train": len(train), "val": len(val), "test": len(test)},
    }
    config.METRICS_V2_FILE.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    log("\nCautions:")
    log("* The test period uses the same assets as training, only later in time.")
    log("* The data follows rules we wrote; scores are not real-world accuracy.")
    log("* Failures in the generator are random events, so a perfect score is impossible.")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.C2_REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nReport saved: {config.C2_REPORT_FILE}")


if __name__ == "__main__":
    main()
