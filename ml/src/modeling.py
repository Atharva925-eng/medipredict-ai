"""
Model helpers for MediPredict AI: metrics, threshold choice and a calibrated model wrapper.

Calibration uses Platt scaling (a small logistic regression on the model's raw
score), fitted on the VALIDATION period only.
"""

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)


class PlattCalibratedModel:
    """Wraps a fitted classifier and rescales its probabilities so they are better calibrated."""

    def __init__(self, base_model, feature_names):
        self.base_model = base_model
        self.feature_names = list(feature_names)
        self.calibrator = LogisticRegression(C=1e6, max_iter=1000)

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def predict_raw(self, X):
        return self.base_model.predict_proba(X[self.feature_names])[:, 1]

    def fit_calibrator(self, X, y):
        self.calibrator.fit(self._logit(self.predict_raw(X)), np.asarray(y))
        return self

    def predict_proba(self, X):
        p = self.calibrator.predict_proba(self._logit(self.predict_raw(X)))[:, 1]
        return np.column_stack([1 - p, p])


def best_f1_threshold(y, p):
    """Probability threshold that gives the best F1 on the given data. Returns (threshold, f1)."""
    precision, recall, thresholds = precision_recall_curve(y, p)
    denom = np.clip(precision[:-1] + recall[:-1], 1e-12, None)
    f1 = 2 * precision[:-1] * recall[:-1] / denom
    i = int(np.argmax(f1))
    return float(thresholds[i]), float(f1[i])


def rank_metrics(y, score):
    """Metrics that only need a ranking score (used for the simple rule baseline)."""
    return {
        "roc_auc": float(roc_auc_score(y, score)),
        "pr_auc": float(average_precision_score(y, score)),
    }


def evaluate(y, p, threshold):
    """Full metric set for probabilities p at a chosen threshold."""
    y = np.asarray(y)
    pred = (np.asarray(p) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    out = {
        "threshold": float(threshold),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "brier": float(brier_score_loss(y, p)),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }
    out.update(rank_metrics(y, p))
    return out
