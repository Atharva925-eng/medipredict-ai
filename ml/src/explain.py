"""
Explainable risk alerts for MediPredict AI (SIMULATED data).

Loads the saved model, computes SHAP contributions, groups them into plain
drivers (vibration, errors, maintenance ...) and writes readable sentences.
Sentences only state what the data shows; otherwise a neutral wording is used.

SHAP shows what moved the MODEL's score. It does not prove what caused a failure.
Contributions are measured against an average row of the training data.
"""

import numpy as np
import pandas as pd
import shap

from ml.src import config
from ml.src.features import ASSET_TYPE_COLUMNS

GUIDANCE_FILE = config.PROJECT_ROOT / "docs" / "guidance" / "maintenance_guidance.csv"

MIN_DRIVER = 0.10  # smallest contribution (calibrated log-odds) worth mentioning
MAX_DRIVERS = 3

DISCLAIMER = (
    "Decision support for technician review. Based on SIMULATED data and a model "
    "that shows what influenced the risk score, not confirmed causes. "
    "Always follow the manufacturer's manual and staff judgment."
)

# Every model feature must belong to exactly one group.
FEATURE_GROUPS = {
    "vibration": ["vibration_mm_s", "vib_mean_7d", "vib_vs_baseline", "vib_change_30d"],
    "temperature": ["temperature_c", "temp_mean_7d", "temp_vs_baseline", "temp_change_30d"],
    "errors": ["error_count_daily", "error_mean_7d", "error_mean_30d", "error_increase", "error_vs_baseline"],
    "maintenance": ["service_overdue_days", "service_interval_ratio"],
    "usage": ["usage_hours_today", "usage_ratio_7d"],
    "asset_age": ["asset_age_years"],
    "recent_repair": ["days_since_return"],
    "humidity": ["ambient_humidity_pct"],
    "asset_type": list(ASSET_TYPE_COLUMNS),
}

GROUP_LABELS = {
    "vibration": "Vibration",
    "temperature": "Temperature",
    "errors": "Errors",
    "maintenance": "Maintenance status",
    "usage": "Usage",
    "asset_age": "Asset age",
    "recent_repair": "Recent repair",
    "humidity": "Ambient humidity",
    "asset_type": "Asset type",
}

# Extra context columns shown as "the data behind the alert".
EVIDENCE_EXTRA = {
    "maintenance": ["days_since_last_service", "service_interval_days"],
    "usage": ["usage_mean_7d", "usage_baseline"],
}


# ------------------------------------------------------------ risk levels
def risk_levels(p, threshold):
    p = np.asarray(p, dtype=float)
    return np.select(
        [p >= threshold * config.RISK_HIGH_MULTIPLE, p >= threshold],
        ["High", "Medium"],
        default="Low",
    )


def risk_level(p, threshold):
    return str(risk_levels([p], threshold)[0])


# ------------------------------------------------------------- guidance
def load_guidance():
    df = pd.read_csv(GUIDANCE_FILE)
    return {(r.asset_type, r.driver_group): (r.inspection_check, r.source) for r in df.itertuples()}


def lookup_check(guidance, asset_type, group):
    hit = guidance.get((asset_type, group)) or guidance.get(("*", group))
    if hit is None:
        return {"text": "Review this factor during inspection", "source": "default"}
    return {"text": hit[0], "source": hit[1]}


# -------------------------------------------------------------- sentences
def _val(row, name):
    try:
        return float(row[name])
    except KeyError:
        return float("nan")


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def phrase_for(group, row):
    """Plain-language wording for a factor that INCREASES risk. True to the data, or neutral."""
    if group == "vibration":
        if _val(row, "vib_vs_baseline") > 0.05:
            return "vibration is above this asset's normal level"
        return "vibration level adds to the risk score"
    if group == "temperature":
        if _val(row, "temp_vs_baseline") > 0.5:
            return "temperature is above this asset's normal level"
        return "temperature adds to the risk score"
    if group == "errors":
        if _val(row, "error_increase") > 0.05:
            return "errors increased over the past week"
        if _val(row, "error_vs_baseline") > 0.05:
            return "errors are above this asset's normal level"
        return "error count adds to the risk score"
    if group == "maintenance":
        overdue = _val(row, "service_overdue_days")
        ratio = _val(row, "service_interval_ratio")
        if overdue > 0:
            return f"maintenance is overdue by {_plural(int(round(overdue)), 'day')}"
        if ratio >= 0.75:
            return f"maintenance is due soon ({ratio:.0%} of the service interval has passed)"
        return "time since the last service adds to the risk score"
    if group == "usage":
        ratio = _val(row, "usage_ratio_7d")
        if ratio > 1.05:
            return f"usage is {ratio - 1:.0%} above its usual range"
        return "usage adds to the risk score"
    if group == "recent_repair":
        if _val(row, "days_since_return") < 30:
            return "the asset recently returned from a repair"
        return "repair history adds to the risk score"
    if group == "asset_age":
        return "asset age adds to the risk score"
    if group == "humidity":
        return "ambient humidity adds to the risk score"
    return f"{GROUP_LABELS.get(group, group).lower()} adds to the risk score"


# --------------------------------------------------------------- explainer
class RiskExplainer:
    """SHAP explanations for the saved Logistic Regression risk model."""

    def __init__(self, bundle, background):
        self.cal = bundle["model"]
        self.cols = list(bundle["feature_columns"])
        self.threshold = float(bundle["threshold"])

        steps = getattr(self.cal.base_model, "named_steps", {})
        if "logisticregression" not in steps or "standardscaler" not in steps:
            raise ValueError(
                "Stage D supports the Logistic Regression pipeline chosen in Stage C2. "
                "The saved model is different; ask your mentor before continuing."
            )
        self.scaler = steps["standardscaler"]
        self.lr = steps["logisticregression"]
        # Platt calibration is a straight line on the log-odds, so SHAP values scale by its slope.
        self.slope = float(self.cal.calibrator.coef_[0][0])

        self.groups = {g: [c for c in cols if c in self.cols] for g, cols in FEATURE_GROUPS.items()}
        self.groups = {g: c for g, c in self.groups.items() if c}
        covered = {c for cols in self.groups.values() for c in cols}
        missing = set(self.cols) - covered
        if missing:
            raise ValueError(f"Features without a driver group: {sorted(missing)}")

        self.explainer = shap.LinearExplainer(self.lr, self.scaler.transform(background[self.cols]))
        self.guidance = load_guidance()

    # ---- numbers
    def predict_proba(self, X):
        return self.cal.predict_proba(X)[:, 1]

    def _raw_shap(self, X):
        scaled = self.scaler.transform(X[self.cols])
        sv = self.explainer.shap_values(scaled)
        if isinstance(sv, list):
            sv = sv[-1]
        return np.asarray(sv), scaled

    def contributions(self, X):
        """Per-feature contribution to the CALIBRATED log-odds (positive = raises risk)."""
        sv, _ = self._raw_shap(X)
        return pd.DataFrame(sv * self.slope, columns=self.cols, index=X.index)

    def group_contributions(self, contrib):
        return pd.DataFrame(
            {g: contrib[cols].sum(axis=1) for g, cols in self.groups.items()}, index=contrib.index
        )

    def check_additivity(self, X):
        """Largest gap between (base value + sum of SHAP values) and the model's raw log-odds."""
        sv, scaled = self._raw_shap(X)
        base = float(np.ravel(self.explainer.expected_value)[0])
        return float(np.max(np.abs(base + sv.sum(axis=1) - self.lr.decision_function(scaled))))

    # ---- alerts
    def explain(self, X):
        X = X.reset_index(drop=True)
        p = self.predict_proba(X)
        groups = self.group_contributions(self.contributions(X))
        return [self._one(X.iloc[i], groups.iloc[i], float(p[i])) for i in range(len(X))]

    def _one(self, row, g, p):
        level = risk_level(p, self.threshold)
        g = g.drop(labels=["asset_type"], errors="ignore")  # asset type only shifts the baseline
        pos = g[g > 0].sort_values(ascending=False)
        neg = g[g < 0].sort_values()
        total_pos = float(pos.sum())
        asset_type = str(row["asset_type"])

        drivers = []
        for grp, val in pos.items():
            if len(drivers) >= MAX_DRIVERS or val < MIN_DRIVER:
                break
            cols = self.groups[grp] + EVIDENCE_EXTRA.get(grp, [])
            drivers.append(
                {
                    "group": grp,
                    "label": GROUP_LABELS[grp],
                    "phrase": phrase_for(grp, row),
                    "contribution_log_odds": round(float(val), 3),
                    "share_of_increase": round(float(val) / total_pos, 3) if total_pos else 0.0,
                    "evidence": {c: round(float(row[c]), 3) for c in cols if c in row.index},
                    "recommended_check": lookup_check(self.guidance, asset_type, grp),
                }
            )

        reducing = [
            {"group": grp, "label": GROUP_LABELS[grp], "contribution_log_odds": round(float(v), 3)}
            for grp, v in neg.items()
            if v <= -MIN_DRIVER
        ][:2]

        phrases = [d["phrase"] for d in drivers]
        if phrases:
            text = f"{level} risk ({p:.0%}): " + "; ".join(phrases) + "."
        elif level == "Low":
            text = f"Low risk ({p:.0%}): no factor is pushing the risk up noticeably."
        else:
            text = f"{level} risk ({p:.0%}): no single factor stands out; the score comes from several small effects."

        return {
            "asset_id": str(row["asset_id"]),
            "asset_type": asset_type,
            "date": str(row["date"])[:10],
            "risk_probability": round(p, 4),
            "risk_level": level,
            "alert_threshold": round(self.threshold, 4),
            "flagged": bool(p >= self.threshold),
            "explanation": text,
            "drivers": drivers,
            "reducing_factors": reducing,
            "inspection_priorities": [d["recommended_check"]["text"] for d in drivers],
            "disclaimer": DISCLAIMER,
        }
