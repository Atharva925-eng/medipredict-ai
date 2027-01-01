# Data Import Design (administrator only)

## Flow
1. Upload (POST /api/imports): a CSV is saved to the git-ignored folder backend/uploads. The API returns the column names, a suggested mapping and a preview of 5 rows. Nothing touches the data tables.
2. Validate (POST /api/imports/{id}/validate): the administrator sends the mapping {our field: file column}. The whole file is checked and a report is returned (rows accepted and rejected, reasons with counts, up to 50 examples with line numbers). This can be repeated with another mapping.
3. Commit (POST /api/imports/{id}/commit): requires confirm_permission = true (written permission, identifying details removed), the accepted-row count the administrator saw, and accept_rejected_rows = true if any rows were rejected. The file is checked again first (its hash must be unchanged) and rows are loaded in 5,000-row chunks in one transaction. Staged files are deleted afterwards.
4. Rollback (POST /api/imports/{id}/rollback) deletes exactly that batch's rows. Cancel (POST /api/imports/{id}/cancel) discards a pending or validated upload.

## Data types and fields
See GET /api/imports/fields. Import assets first, then readings and events.
- assets: asset_code, asset_name, asset_type, area, install_year, criticality (1-3), service_interval_days; optional model_type, serial_number.
- readings: asset_code, reading_date, usage_hours_today, cumulative_operating_hours, days_since_last_service, temperature_c, vibration_mm_s, error_count_daily, ambient_humidity_pct.
- events: asset_code, event_date, event_type (preventive_service, failure, corrective_repair, inspection); optional description.

## Rules
- Administrator only. Every step is written to the audit log with the user id (file contents are never logged).
- Only mapped columns are stored. Unmapped columns are ignored and reported as a warning.
- Readings and events can only be imported for assets that were themselves imported, so simulated and real data never mix on one asset.
- Asset type must be one the model was trained on (Ventilator, Generator, UPS, HVAC Air Handling Unit, Medical Gas Compressor).
- Duplicate keys are rejected: asset code, (asset, date) for readings, (asset, date, type) for events, both within the file and against the database.
- Values must be inside documented ranges (for example usage 0-24 hours, temperature 0-130, humidity 0-100). Ranges are in backend/app/services/importer.py.
- Text is cleaned of control characters and length-limited. Dates must be YYYY-MM-DD.
- Limits: 20 MB, 200,000 rows, 60 columns, UTF-8 text.
- Rows are never changed silently: a row either passes every check or is rejected with a reason.

## Privacy
Real data needs the hospital's written permission. Remove patient and staff identifying details before upload. Do not put names in description fields. Staged files are stored only until commit or cancel, and backend/uploads is excluded from Git.

## What import does NOT do
- It does not score imported data. Imported assets appear without a risk score and are listed as unscored in the queue.
- It does not retrain the model. The current model was trained on SIMULATED data and is not validated on real equipment.
- It does not check that the data is true, only that it is well-formed and plausible.

## Limitations (state in the final report)
1. Processing is synchronous (no background job or progress bar); large files are limited to 200,000 rows.
2. Rows with missing values are rejected because the tables require complete rows.
3. Assets with maintenance schedules cannot be rolled back in the app.
4. Abandoned uploads stay in staging until an administrator cancels them.
5. Values are not converted between units; the file must already use degrees Celsius, mm/s, hours and percent.
