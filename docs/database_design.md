# Database Design (PostgreSQL, SIMULATED data in version 1)

## Tables
| Table | Purpose |
|---|---|
| assets | Registered equipment: type, area, criticality (1-3), planned service interval |
| daily_readings | Daily sensor and usage readings per asset (unique per asset and date) |
| maintenance_events | Preventive services, failures, repairs, inspections (history markers) |
| risk_predictions | Daily risk score and level per asset, linked to a model version |
| alerts | Explainable alerts: score, sentence, SHAP drivers with evidence, suggested checks |
| maintenance_schedules | Feature 4: inspection date and status (Scheduled, Completed, Deferred), linked to an alert and asset |
| model_versions | Which model, feature set and alert threshold produced the scores |
| users | Accounts with role administrator or technician (login comes in a later stage) |
| audit_logs | Who did what and when (actions are logged by the backend later) |
| import_batches | One row per file import, for the future Data Import page |

## Simulated versus imported data
Every data row has data_source = 'simulated' or 'imported'. Imported rows must belong to an
import batch (a database rule enforces this). This lets the app:
- filter simulated and imported data separately and never mix them silently,
- roll back a bad import by deleting its batch,
- record every import in the audit log.

## Planned Data Import (later stages)
1. Administrator chooses the data type (assets, readings or events) and uploads a CSV.
2. Columns are mapped to ours; a validation report lists accepted and rejected rows with reasons.
3. Large files are loaded in chunks as a background job with a status.
4. Import history shows who, when, how many rows, accepted or rejected.
Importing stores data so the existing model can score it. Retraining is a separate, deliberate
administrator action: it must use a date-based split and compare the new model with the current
one, and it never replaces the current model automatically. Real failure records are required
for training. Real data needs the hospital's written permission and removal of patient and staff details.

## Scores and alerts
- risk_predictions holds a score for every asset and day. Risk levels are relative to the alert threshold
  stored in model_versions (Low below it, Medium from 1x to 2x, High 2x or more).
- alerts currently exist for the latest day only. The backend will create alerts for other dates on demand.
- Suggested default dates for the demo: latest day (2026-12-25) and a showcase day (2026-07-10, inside the test period). Both are labelled simulated snapshots.

## Rules enforced by the database
Unique asset code; one reading and one prediction per asset, date and model; probability between 0 and 1;
risk level in Low, Medium, High; schedule status in Scheduled, Completed, Deferred; criticality 1 to 3;
imported rows need a batch.

## Limitations
1. All current data is SIMULATED.
2. create_all does not alter existing tables; a migration tool will be added if the design changes.
3. Passwords will be stored only as hashes, never as plain text.
