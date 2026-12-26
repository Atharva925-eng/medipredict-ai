"""
Stage C, step 2: train and compare models, calibrate the best, test it ONCE, save it.

Order of events:
  1. Train 3 models on the TRAIN period.
  2. Compare them on the VALIDATION period and pick the best (by PR-AUC).
  3. Calibrate the winner and choose its alert threshold on VALIDATION.
  4. Score the TEST period once, for the winner only.

All data is SIMULATED, so these metrics are NOT real-world accuracy.

Run from the project root:
    python ml/scripts/06_train_models.py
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
import seaborn as sns
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, precision_recall_curve, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.src import config
from ml.src.features import FEATURE_COLUMNS
from ml.src.modeling import PlattCalibratedModel, best_f1_threshold, evaluate, rank_metrics

T = config.TARGET_COLUMN
BLUE = "#1a6b8a"
report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def make_models():
    return {
        "Logistic Regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000)
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=20, n_jobs=-1, random_state=config.RANDOM_SEED
        ),
        "XGBoost": XGBClassifier(
            n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
            colsample_bytree=0.8, eval_metric="logloss", n_jobs=-1,
            random_state=config.RANDOM_SEED,
        ),
    }


def save_figures(y, p_raw, p_cal, threshold):
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    fpr, tpr, _ = roc_curve(y, p_cal)
    axes[0].plot(fpr, tpr, color=BLUE)
    axes[0].plot([0, 1], [0, 1], "--", color="grey")
    axes[0].set_title(f"ROC curve (test, AUC = {roc_auc_score(y, p_cal):.3f})")
    axes[0].set_xlabel("False positive rate")
    axes[0].set_ylabel("True positive rate")

    prec, rec, _ = precision_recall_curve(y, p_cal)
    axes[1].plot(rec, prec, color=BLUE)
    axes[1].axhline(float(np.mean(y)), linestyle="--", color="grey", label="random guess")
    axes[1].set_title("Precision-recall curve (test)")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend()

    for label, p in (("raw model", p_raw), ("calibrated", p_cal)):
        frac, mean_pred = calibration_curve(y, p, n_bins=10, strategy="quantile")
        axes[2].plot(mean_pred, frac, marker="o", label=label)
    axes[2].plot([0, 1], [0, 1], "--", color="grey", label="perfect")
    axes[2].set_title("Calibration (test)")
    axes[2].set_xlabel("Predicted probability")
    axes[2].set_ylabel("Observed failure rate")
    axes[2].legend()
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "06_roc_pr_calibration.png", dpi=130)
    plt.close(fig)

    pred = (p_cal >= threshold).astype(int)
    cm = pd.crosstab(pd.Series(y.to_numpy(), name="Actual"), pd.Series(pred, name="Predicted"))
    cm = cm.reindex(index=[0, 1], columns=[0, 1], fill_value=0)
    fig, ax = plt.subplots(figsize=(5, 4.2))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", ax=ax, cbar=False)
    ax.set_title(f"Confusion matrix (test, threshold {threshold:.2f})")
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "06_confusion_matrix.png", dpi=130)
    plt.close(fig)


def main() -> None:
    if not config.PROCESSED_TRAIN_FEATURES.exists():
        sys.exit("Missing features. Run ml/scripts/05_build_features.py first.")

    df = pd.read_csv(config.PROCESSED_TRAIN_FEATURES, parse_dates=["date"])
    train, val, test = (df[df["split"] == s] for s in ["train", "val", "test"])
    X_tr, y_tr = train[FEATURE_COLUMNS], train[T]
    X_va, y_va = val[FEATURE_COLUMNS], val[T]
    X_te, y_te = test[FEATURE_COLUMNS], test[T]

    log("MediPredict AI - Stage C model report")
    log("(Data is SIMULATED. Metrics are NOT real-world accuracy.)")
    log("=" * 72)
    log(f"Features used ({len(FEATURE_COLUMNS)}): {', '.join(FEATURE_COLUMNS)}")
    log(f"Rows: train {len(train):,} | validation {len(val):,} | test {len(test):,}")
    log(f"Positive rate: train {y_tr.mean():.1%} | validation {y_va.mean():.1%} | test {y_te.mean():.1%}")

    # ---- 1 and 2: train, compare on validation ----
    log("\n--- Model comparison on VALIDATION (models trained on TRAIN) ---")
    log(f"  {'model':<22} {'ROC-AUC':>8} {'PR-AUC':>8} {'Brier':>8} {'thr':>6} {'prec':>6} {'recall':>7} {'F1':>6}")
    fitted, val_rows = {}, {}
    for name, model in make_models().items():
        model.fit(X_tr, y_tr)
        p = model.predict_proba(X_va)[:, 1]
        thr, _ = best_f1_threshold(y_va, p)
        m = evaluate(y_va, p, thr)
        fitted[name], val_rows[name] = model, m
        log(
            f"  {name:<22} {m['roc_auc']:>8.3f} {m['pr_auc']:>8.3f} {m['brier']:>8.4f} "
            f"{thr:>6.2f} {m['precision']:>6.2f} {m['recall']:>7.2f} {m['f1']:>6.2f}"
        )

    rule_val = rank_metrics(y_va, val["service_interval_ratio"])
    log(f"  {'(rule: service ratio)':<22} {rule_val['roc_auc']:>8.3f} {rule_val['pr_auc']:>8.3f}   reference only, not eligible")
    log(f"  Random guess PR-AUC equals the positive rate: {y_va.mean():.3f}")

    best = max(val_rows, key=lambda n: val_rows[n]["pr_auc"])
    log(f"\nSelected model (highest validation PR-AUC): {best}")

    # ---- 3: calibrate on validation, choose threshold ----
    cal = PlattCalibratedModel(fitted[best], FEATURE_COLUMNS).fit_calibrator(X_va, y_va)
    p_val_cal = cal.predict_proba(X_va)[:, 1]
    threshold, val_f1 = best_f1_threshold(y_va, p_val_cal)
    log(f"Calibrated on validation. Alert threshold (best F1 on validation): {threshold:.3f} (F1 {val_f1:.3f})")

    # ---- 4: test, once ----
    p_raw = cal.predict_raw(X_te)
    p_cal = cal.predict_proba(X_te)[:, 1]
    test_m = evaluate(y_te, p_cal, threshold)
    raw_brier = float(brier_score_loss(y_te, p_raw))
    rule_test = rank_metrics(y_te, test["service_interval_ratio"])

    log("\n--- TEST period results (selected model, scored once) ---")
    log(f"  ROC-AUC   : {test_m['roc_auc']:.3f}")
    log(f"  PR-AUC    : {test_m['pr_auc']:.3f}   (random guess = {y_te.mean():.3f})")
    log(f"  Precision : {test_m['precision']:.3f}")
    log(f"  Recall    : {test_m['recall']:.3f}")
    log(f"  F1-score  : {test_m['f1']:.3f}")
    log(f"  Brier     : {test_m['brier']:.4f} calibrated vs {raw_brier:.4f} raw (lower is better)")
    log(f"  Confusion matrix: TN {test_m['tn']:,}  FP {test_m['fp']:,}  FN {test_m['fn']:,}  TP {test_m['tp']:,}")
    log(f"  Rule baseline (service ratio only): ROC-AUC {rule_test['roc_auc']:.3f}, PR-AUC {rule_test['pr_auc']:.3f}")

    log("\nTest results by asset type (calibrated probabilities):")
    log(f"  {'type':<26} {'rows':>7} {'pos rate':>9} {'ROC-AUC':>8}")
    for t, g in test.assign(p=p_cal).groupby("asset_type"):
        auc = f"{roc_auc_score(g[T], g['p']):.3f}" if g[T].nunique() == 2 else "n/a"
        log(f"  {t:<26} {len(g):>7,} {g[T].mean():>9.1%} {auc:>8}")

    save_figures(y_te, p_raw, p_cal, threshold)
    log("\nFigures saved: 06_roc_pr_calibration.png, 06_confusion_matrix.png")

    # ---- save ----
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": cal,
        "model_name": best,
        "threshold": threshold,
        "feature_columns": FEATURE_COLUMNS,
        "note": "Trained on the SIMULATED training fleet. Not validated on real hospital data.",
    }
    joblib.dump(bundle, config.MODEL_FILE)
    log(f"Model saved: {config.MODEL_FILE}")

    metrics = {
        "note": "SIMULATED data. Not real-world accuracy.",
        "selected_model": best,
        "threshold": threshold,
        "validation": val_rows,
        "test": test_m,
        "test_raw_brier": raw_brier,
        "rule_baseline_test": rule_test,
        "rows": {"train": len(train), "val": len(val), "test": len(test)},
    }
    config.METRICS_FILE.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    log("\nCautions:")
    log("* The test period uses the same assets as training, only later in time.")
    log("  It does not show how the model handles a brand-new machine.")
    log("* The data follows rules we wrote, so good scores mean the model recovered them.")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.MODEL_REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nReport saved: {config.MODEL_REPORT_FILE}")


if __name__ == "__main__":
    main()
