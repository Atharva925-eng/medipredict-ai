# MediPredict AI - Scope of Version 1

## Purpose
A maintenance AID for a prototype. Predictions and rankings support, and never
replace, the judgment of maintenance staff and clinical engineers.

## Data statement
All asset data is SYNTHETIC / SIMULATED. Model results do not represent real
hospital equipment performance. Real use would require retraining and
validation on real hospital data.

## Features included in version 1
1. Explainable failure alerts: risk score plus the data behind the alert, in
   plain language (for example: usage above its usual range, errors increased,
   maintenance overdue). Built from SHAP values and rule-based wording.
2. Maintenance priority queue: ranked list using predicted risk and asset
   criticality (a simple level per asset).
3. Prediction history and trends: stored risk scores and alerts per asset,
   a rising/falling trend chart, and maintenance records marked on the history.
4. Maintenance scheduling: staff set an inspection date for an alert and set
   status to Scheduled, Completed or Deferred. Stored in PostgreSQL.

## Not in version 1 (possible later)
5. Full maintenance and downtime history
6. Facility impact view (area or service linked to an asset)
7. Advanced critical asset prioritization

## Assets (proposed, to be confirmed in Stage B)
A small demo fleet of about 12 assets, all simulated:
- Ventilators (reusing the existing synthetic generator): about 6
- Infrastructure: generator (2), UPS (2), HVAC / air handling unit (1), medical gas compressor (1)
Each asset gets a simple criticality level (for example 1 = low, 2 = medium, 3 = high).

## Technology
Python, scikit-learn, XGBoost, SHAP, FastAPI, SQLAlchemy, PostgreSQL, React (Vite), Tailwind CSS, Recharts.
