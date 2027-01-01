# MediPredict AI

Intelligent predictive maintenance for healthcare equipment (final-year AIML project).

Goal: estimate the probability that a piece of equipment (starting with ventilators)
fails within the next 30 days, explain the prediction with SHAP, and help prioritize
maintenance through a web dashboard.

> Note: Until real hospital data is available, the prototype uses clearly documented
> synthetic data. Results on synthetic data do not represent real hospital performance.

## Status
- [x] Phase 1: Environment setup
- [x] Phase 2: Synthetic data, preprocessing, target creation
- [x] Phase 3: Exploratory data analysis
- [x] Stage A: Environment setup for extended scope (features 1-4, infrastructure assets)
- [x] Stage B: Asset registry and simulated fleet data (12 demo + 60 training assets)
- [x] Stage C: Feature engineering and first model (3 models compared, calibrated, saved)
- [x] Stage C2: Improved features compared on validation (v2 model saved)
- [x] Stage D: SHAP explainable alerts (feature 1) with risk levels and inspection guidance
- [x] Stage E: PostgreSQL tables (assets, readings, events, predictions, alerts, schedules, audit) loaded with simulated data
- [x] Stage F: FastAPI backend (alerts, priority queue, history and trends, maintenance scheduling)
- [x] Stage G: Authentication, administrator and technician roles, audit log
- [x] Stage G2: Administrator-only CSV Data Import (mapping, validation report, chunked load, rollback)
- [x] Stage H1: Frontend foundation (Poppins theme, login, app shell, dashboard)