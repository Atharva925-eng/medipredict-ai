"""
Stage D: SHAP explanations, risk levels and alerts for the 12 demo assets.

All data is SIMULATED. Alerts are decision support for technician review.

Run from the project root:
    python ml/scripts/08_explain_alerts.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from ml.src import config
from ml.src.explain import DISCLAIMER, RiskExplainer, risk_levels

T = config.TARGET_COLUMN
RED, GREEN = "#c0392b", "#1e8449"
report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def level_table(name, df, p, threshold):
    lv = pd.Series(risk_levels(p, threshold), index=df.index)
    log(f"  {name}:")
    log(f"    {'level':<8} {'rows':>8} {'share':>7} {'observed failure rate':>22}")
    rates = []
    for level in ["Low", "Medium", "High"]:
        m = lv == level
        n = int(m.sum())
        rate = float(df.loc[m, T].mean()) if n else float("nan")
        rates.append(rate)
        log(f"    {level:<8} {n:>8,} {n / len(df):>7.1%} {rate:>22.1%}")
    ok = all(a < b for a, b in zip(rates, rates[1:]))
    log(f"    Observed rate rises Low -> Medium -> High: {'yes' if ok else 'NO (see note)'}")


def main() -> None:
    needed = [config.MODEL_V2_FILE, config.PROCESSED_TRAIN_FEATURES_V2,
              config.PROCESSED_DEMO_FEATURES_V2, config.DEMO_ASSETS_FILE]
    for f in needed:
        if not f.exists():
            sys.exit(f"Missing {f}. Run the earlier stage scripts first (Stage C2: 07_improve_features.py).")

    log("MediPredict AI - Stage D explainable alerts report")
    log("(Data is SIMULATED. Alerts are decision support, not a replacement for staff judgment.)")
    log("=" * 76)

    bundle = joblib.load(config.MODEL_V2_FILE)
    feats = pd.read_csv(config.PROCESSED_TRAIN_FEATURES_V2, parse_dates=["date"])
    train, val, test = (feats[feats["split"] == s] for s in ["train", "val", "test"])
    background = train.sample(n=min(3000, len(train)), random_state=config.RANDOM_SEED)

    ex = RiskExplainer(bundle, background)
    thr = ex.threshold
    log(f"Model: {bundle['model_name']} | feature set: {bundle['feature_set']} | {len(ex.cols)} features")
    log(f"Alert threshold: {thr:.3f} | calibration slope: {ex.slope:.3f}")
    log(f"Risk levels: Low < {thr:.3f} <= Medium < {thr * config.RISK_HIGH_MULTIPLE:.3f} <= High")

    # ---- 1. correctness check
    err = ex.check_additivity(val.sample(n=500, random_state=1))
    log(f"\nSHAP additivity check (base value + SHAP sum vs model output): max error {err:.2e}")
    if err > 1e-5:
        log("  WARNING: error is larger than expected. Tell your mentor before continuing.")

    # ---- 2. do the levels mean something?
    log("\n--- Risk levels versus what actually happened (descriptive check, nothing is tuned) ---")
    level_table("validation", val, ex.predict_proba(val), thr)
    level_table("test", test, ex.predict_proba(test), thr)

    # ---- 3. global drivers
    vs = val.sample(n=min(2000, len(val)), random_state=2)
    groups_val = ex.group_contributions(ex.contributions(vs))
    global_imp = groups_val.abs().mean().sort_values(ascending=False)
    log("\n--- Global drivers: average size of each group's push on the risk score (validation) ---")
    for g, v in global_imp.items():
        log(f"   {g:<15} {v:.3f}")
    log("   (humidity has no real effect in the generator, so it should be near the bottom)")

    # ---- 4. demo fleet
    d = pd.read_csv(config.PROCESSED_DEMO_FEATURES_V2, parse_dates=["date"])
    assets = pd.read_csv(config.DEMO_ASSETS_FILE).set_index("asset_id")

    p_all = ex.predict_proba(d)
    history = pd.DataFrame(
        {
            "asset_id": d["asset_id"],
            "date": d["date"].dt.strftime("%Y-%m-%d"),
            "risk_probability": p_all.round(4),
            "risk_level": risk_levels(p_all, thr),
        }
    )
    history.to_csv(config.DEMO_RISK_HISTORY_FILE, index=False)
    log(f"\nDemo risk history saved: {len(history):,} rows -> {config.DEMO_RISK_HISTORY_FILE}")

    latest = d.sort_values("date").groupby("asset_id").tail(1).sort_values("asset_id").reset_index(drop=True)
    alerts = ex.explain(latest)
    for a in alerts:
        info = assets.loc[a["asset_id"]]
        a["asset_name"] = str(info["asset_name"])
        a["area"] = str(info["area"])
        a["criticality"] = int(info["criticality"])
        a["criticality_label"] = str(info["criticality_label"])
    alerts.sort(key=lambda a: -a["risk_probability"])

    log(f"\n--- Alerts for the 12 demo assets, as of {latest['date'].max().date()} (highest risk first) ---")
    log(f"  {'asset':<8} {'area':<18} {'crit':>4} {'risk':>6}  level")
    for a in alerts:
        log(f"  {a['asset_id']:<8} {a['area'][:18]:<18} {a['criticality']:>4} {a['risk_probability']:>6.1%}  {a['risk_level']}")
    counts = pd.Series([a["risk_level"] for a in alerts]).value_counts()
    log("  Levels: " + ", ".join(f"{k} {int(counts.get(k, 0))}" for k in ["High", "Medium", "Low"]))

    log("\nExplanations and suggested inspection checks:")
    for a in alerts:
        log(f"\n  {a['asset_id']} ({a['asset_type']}, {a['area']})")
        log(f"    {a['explanation']}")
        for dr in a["drivers"]:
            log(f"      - {dr['label']}: {dr['contribution_log_odds']:+.2f}  | check: {dr['recommended_check']['text']}")
        if a["reducing_factors"]:
            log("      Lowering risk: " + ", ".join(r["label"].lower() for r in a["reducing_factors"]))

    payload = {
        "note": "SIMULATED data. " + DISCLAIMER,
        "as_of_date": str(latest["date"].max().date()),
        "alert_threshold": thr,
        "alerts": alerts,
    }
    config.DEMO_ALERTS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    log(f"\nAlerts saved: {config.DEMO_ALERTS_FILE}")

    # ---- 5. figure
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    top = alerts[0]
    top_row = latest[latest["asset_id"] == top["asset_id"]]
    top_groups = ex.group_contributions(ex.contributions(top_row)).iloc[0].sort_values()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    global_imp.sort_values().plot(kind="barh", ax=axes[0], color="#1a6b8a")
    axes[0].set_title("Average push on risk score by driver (validation)")
    axes[0].set_xlabel("mean |contribution| (log-odds)")
    top_groups.plot(kind="barh", ax=axes[1], color=[RED if v > 0 else GREEN for v in top_groups])
    axes[1].set_title(f"{top['asset_id']}: what moves its score (red raises, green lowers)")
    axes[1].set_xlabel("contribution (log-odds)")
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "08_shap_drivers.png", dpi=130)
    plt.close(fig)
    log("Figure saved: 08_shap_drivers.png")

    log("\nCautions:")
    log("* SHAP shows what moved the model's score, not what caused a failure.")
    log("* Contributions are relative to an average row of the training data.")
    log("* The inspection checks are generic prototype text. Replace them with wording")
    log("  from your hospital's approved maintenance manuals (see docs/explainability_design.md).")
    log("* All data is SIMULATED; the model is modest, so probabilities are modest.")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.D_REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nReport saved: {config.D_REPORT_FILE}")


if __name__ == "__main__":
    main()
