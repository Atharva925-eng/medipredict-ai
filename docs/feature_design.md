# Feature Design (SIMULATED data)

All features use only information available on or before the reading date.

| Feature | Meaning (plain language) | Used later for alert wording |
|---|---|---|
| usage_hours_today | Hours in use today | |
| usage_ratio_7d | Last 7 days of usage divided by the asset's own usual (past) average. Above 1 means busier than usual | "usage is above its usual range" |
| temperature_c | Temperature today | |
| temp_change_30d | Last 7 days average temperature minus last 30 days average | "temperature is rising" |
| vibration_mm_s | Vibration today | |
| vib_change_30d | Last 7 days average vibration minus last 30 days average | "vibration is rising" |
| error_count_daily | Errors logged today | |
| error_mean_7d, error_mean_30d | Average daily errors over 7 and 30 days | |
| error_increase | error_mean_7d minus error_mean_30d. Positive means errors are increasing | "errors increased" |
| service_overdue_days | Days since last service minus the planned interval. Positive means overdue | "maintenance is overdue" |
| service_interval_ratio | Days since last service divided by the planned interval | |
| asset_age_years | Years since install year | |
| ambient_humidity_pct | Room humidity (no effect on failures, by design: a sanity check) | |
| type_* | One-hot columns for the asset type | |

## Target
failure_within_30d = 1 if the asset has a failure in the 30 days AFTER the reading date.

## Split (by date, never random)
Train up to 2025-08-31 | 30-day gap | Validation 2025-10-01 to 2026-03-31 | 30-day gap | Test from 2026-05-01.
The last 30 days of data are removed because their label is unknown.

## Not features
Criticality (used to rank the queue), asset id, date, and anything built from failure events.

## Model workflow
Train 3 models on the train period. Compare on validation (PR-AUC). Calibrate the winner (Platt scaling) and choose its alert threshold on validation. Score the test period once.

## Limitations (state in the final report)
1. SIMULATED data. The model learns rules we wrote; metrics are not real-world accuracy.
2. The test period uses the same assets as training, only later in time.
3. The demo fleet uses the same rules as the training fleet, so it is not independent validation.
4. Neighbouring daily rows of one asset are highly similar, so the effective sample size is smaller than the row count.

## Stage C2: improved features (SIMULATED data)
Added in ml/src/features_v2.py (all past-only):
| Feature | Meaning |
|---|---|
| temp_mean_7d, vib_mean_7d | Smoothed 7-day temperature and vibration levels (less daily noise) |
| temp_vs_baseline, vib_vs_baseline | 7-day level minus the asset's own past average (fixes different normal levels per asset type) |
| error_vs_baseline | 7-day error average minus the asset's own past average |
| days_since_return | Readings since the asset last came back from a gap in the data (for example a repair); capped at 90 |

Four feature sets (A current, B without asset_age_years, C current + new, D new without asset_age_years) were compared with 3 models on VALIDATION only. The winner is calibrated on validation and scored on the test period once. The Stage C model had already been scored on the test period, so the final test numbers have been seen twice and are slightly optimistic.
