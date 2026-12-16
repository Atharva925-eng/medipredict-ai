# Data Dictionary (SYNTHETIC data)

## ventilator_assets.csv (one row per ventilator)
| Column | Meaning |
|---|---|
| asset_id | Unique ID, e.g. V-001 |
| department | ICU, Emergency, Operation Theatre, Respiratory Ward |
| model_type | Generic model: Model-A, Model-B, Model-C |
| install_year | Year placed in service |
| serial_number | Dummy serial number |

## ventilator_daily_readings.csv (one row per asset per working day)
| Column | Meaning | Unit |
|---|---|---|
| asset_id, date | Identify the reading | |
| operating_hours_today | Hours in use that day | hours |
| cumulative_operating_hours | Total lifetime hours | hours |
| days_since_last_service | Days since last service or repair | days |
| motor_temp_c | Motor temperature | deg C |
| vibration_mm_s | Vibration level | mm/s |
| error_count_7d | Error codes logged (daily value of a 7-day count) | count |
| ambient_humidity_pct | Room humidity (no causal effect, by design) | % |
| filter_pressure_drop_kpa | Pressure drop across filter | kPa |

## ventilator_events.csv
| Column | Meaning |
|---|---|
| event_type | preventive_service, failure, corrective_repair |
| date | Date of the event |

## ventilator_labeled.csv (final, Phase 2 output)
Cleaned readings + asset info + `asset_age_years` + target `failure_within_30d`
(1 = a failure occurs within 30 days AFTER the reading date).

## How the synthetic data is made
- Each ventilator has a hidden wear value that grows with usage and drops after service.
- Sensors (temperature, vibration, errors, pressure) are noisy views of wear.
- Daily failure chance rises steeply with wear. After a failure there are 3 repair days with no readings.
- 20% of planned services are postponed.

## Cleaning rules
Duplicates removed; impossible values set to missing; gaps filled with past
values only (max 3 days); remaining incomplete rows dropped; the last 30 days
are removed because their label is unknown.
