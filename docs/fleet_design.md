# Fleet Design (SIMULATED data)

## Purpose
Version 1 of MediPredict AI works on a small SIMULATED hospital fleet. No real
hospital data is used. Rankings and risk scores are a maintenance aid and never
replace the judgment of maintenance staff.

## Two fleets, same rules
| Fleet | Assets | Used for |
|---|---|---|
| Demo fleet | 12 | The assets shown in the application (alerts, queue, history, scheduling) |
| Training fleet | 60 | Training and testing the model in later stages |

A 12-asset fleet produces too few failures to train a model, so a larger
training fleet is generated with a different random seed.

## Demo fleet
| Asset | Type | Area | Criticality |
|---|---|---|---|
| VENT-01, VENT-02 | Ventilator | ICU | 3 (High) |
| VENT-03 | Ventilator | Emergency | 2 (Medium) |
| VENT-04 | Ventilator | Operation Theatre | 2 (Medium) |
| VENT-05, VENT-06 | Ventilator | Respiratory Ward | 2 (Medium) |
| GEN-01, GEN-02 | Generator | Facility / Plant Room | 3 (High) |
| UPS-01 | UPS | ICU | 3 (High) |
| UPS-02 | UPS | Emergency | 2 (Medium) |
| HVAC-01 | HVAC Air Handling Unit | Facility / Plant Room | 2 (Medium) |
| MGC-01 | Medical Gas Compressor | Facility / Plant Room | 3 (High) |

## Criticality rule (an assumption, not hospital data)
1 = low, 2 = medium, 3 = high. ICU ventilators, generators, medical gas
compressors and ICU UPS units are 3. Other ventilators, other UPS units and
HVAC are 2. Defined in `ml/src/fleet_spec.py`.

## Data columns
Readings (one row per asset per day in service): usage_hours_today,
cumulative_operating_hours, days_since_last_service, service_interval_days
(the planned interval), temperature_c, vibration_mm_s, error_count_daily,
ambient_humidity_pct.
Events: preventive_service, failure, corrective_repair.

## How the data is made
- Each asset has a hidden wear value that grows with usage and time, and drops after service.
- Temperature, vibration and error counts are noisy views of wear.
- Daily failure chance rises steeply with wear. After a failure the asset is out of service for a few days (no readings).
- Planned services are sometimes postponed. Some demo assets are made "neglected" (more postponement) so the demo shows a mix of risk levels.
- Humidity has NO effect on failures, by design (a sanity check for explainability).
- This data has no injected missing values or sensor glitches. Real data would, and would need cleaning.

## Limitations (state these in the final report)
1. All data is SIMULATED. It does not represent real hospital equipment.
2. Failures follow a wear model we wrote, so a model recovers our own rules. Metrics are not real-world accuracy.
3. The demo fleet and training fleet come from the same rules, so results on the demo fleet are not an independent validation.
4. Criticality levels are simple assumptions, not a hospital risk assessment.
5. Real use needs retraining and validation on real hospital data.
