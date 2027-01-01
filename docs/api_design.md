# API Design (version 1, SIMULATED data)

Run: `python -m uvicorn backend.app.main:app --reload`  then open http://127.0.0.1:8000/docs

No login exists yet (planned next). Until then, anyone who can reach the API can change schedules: run it locally only.

## Endpoints
| Method and path | Purpose |
|---|---|
| GET /api/health | Database connection and model file check |
| GET /api/dates | First, latest and showcase dates |
| GET /api/dashboard?date= | Counts by risk level, flagged assets, service overdue, average risk by area, schedule counts |
| GET /api/assets?date=&area=&asset_type=&search= | Equipment list with the risk score on that date |
| GET /api/assets/{code}?date= | One asset: details, reading and service status on that date |
| GET /api/alerts?date=&level=&flagged_only= | Explainable alerts (feature 1) |
| GET /api/alerts/{code}?date= | One asset's alert |
| GET /api/queue?date=&flagged_only=&area=&asset_type= | Maintenance priority queue (feature 2) |
| GET /api/assets/{code}/history?end=&days= | Risk history, trend, markers, stored alerts, schedules (feature 3) |
| POST /api/schedules | Schedule an inspection (feature 4) |
| GET /api/schedules?status=&asset_code= | List schedules |
| GET /api/schedules/{id} | One schedule |
| PATCH /api/schedules/{id} | Change status (Scheduled, Completed, Deferred), date, assignee, notes |

All date parameters are optional (default: latest day) and mean "as of that simulated date".

## Rules (our assumptions, adjustable in backend/app/core/rules.py)
- **Priority score** = risk probability x criticality weight (1: 1.0, 2: 1.5, 3: 2.0). It is a ranking number, not a probability. Example: 15% risk at criticality 3 (0.30) ranks above 25% risk at criticality 1 (0.25).
- **Trend**: mean risk of the last 7 scored days versus the 7 before. Change above +0.02 is rising, below -0.02 falling, otherwise stable.
- **Low-risk alerts return no inspection checks.**
- **Scheduling**: one Scheduled inspection per asset at a time; Deferred requires a reason in notes; Completed schedules are final; every create and update is written to audit_logs.
- **Alerts on demand**: if a date has no stored alerts, the API rebuilds features from database readings (past data only), scores them with the saved model, explains them with SHAP and stores them.

## Limitations (state in the final report)
1. SIMULATED data; the model is modest, so probabilities are modest.
2. A completed inspection does not change the risk score. The model uses sensor readings and days since the last service only.
3. Assets in repair on a date have no reading and no score (listed as unscored_assets).
4. The SHAP background sample is read from the training feature file at startup. A production system would store it with the model.
5. Medium alerts can still carry generic inspection checks when a driver's contribution is small.
6. No authentication or roles yet, so audit entries have no user.
7. The priority weights are an assumption, not a hospital risk assessment.

## Update (Stage G): authentication
Login is now required for every endpoint except /api/health, /api/auth/login and /docs. Send the header `Authorization: Bearer <token>`. New endpoints: POST /api/auth/login, GET /api/auth/me, POST /api/auth/change-password, GET/POST /api/users, PATCH /api/users/{id}, GET /api/audit-logs (administrator only). Schedule changes now record the user. See docs/security_design.md.

## Update (Stage G2): Data Import (administrator only)
GET /api/imports/fields, GET /api/imports, GET /api/imports/{id}, POST /api/imports (multipart upload), POST /api/imports/{id}/validate, /commit, /rollback, /cancel. See docs/import_design.md.
