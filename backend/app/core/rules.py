"""Business rules for the MediPredict AI API (our assumptions, documented in docs/api_design.md)."""

import datetime as dt

MODEL_VERSION_NAME = "risk_model_v2"

# Suggested demo date: inside the test period, several assets flagged. A simulated snapshot.
SHOWCASE_DATE = dt.date(2026, 7, 10)

# Priority queue: risk probability multiplied by a criticality weight.
CRITICALITY_WEIGHT = {1: 1.0, 2: 1.5, 3: 2.0}

# Trend: mean risk of the last 7 scored days versus the 7 scored days before.
TREND_WINDOW = 7
TREND_MIN_CHANGE = 0.02


def priority_score(risk_probability: float, criticality: int) -> float:
    """Ranking number for the maintenance queue. It is NOT a probability."""
    return float(risk_probability) * CRITICALITY_WEIGHT[int(criticality)]


def trend_direction(recent_mean: float, previous_mean: float) -> str:
    change = recent_mean - previous_mean
    if change > TREND_MIN_CHANGE:
        return "rising"
    if change < -TREND_MIN_CHANGE:
        return "falling"
    return "stable"
