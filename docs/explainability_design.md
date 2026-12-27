# Explainability Design (SIMULATED data)

## What an alert contains
- Risk probability (calibrated, 30-day failure) and a level: Low, Medium or High.
- A plain sentence, for example: "High risk (34%): vibration is above this asset's normal level; errors increased over the past week; maintenance is overdue by 12 days."
- Up to 3 drivers, each with the data behind it (evidence), its size, and a suggested inspection check.
- Up to 2 factors that lower the risk.

## Method
1. The saved model is a calibrated Logistic Regression. SHAP (LinearExplainer) gives each feature's contribution to the risk score. They add up exactly to the model output (checked in the script).
2. The 18 features are grouped into drivers (vibration, temperature, errors, maintenance, usage, recent repair, humidity, asset age, asset type), because correlated features share credit.
3. Only groups that RAISE risk by at least 0.10 (log-odds) are named. Asset type is never named, it only shifts the baseline.
4. Sentences state a fact (for example "overdue by N days") only when the data supports it. Otherwise a neutral wording such as "adds to the risk score" is used. Tests check this.

## Risk levels
Relative to the alert threshold chosen in Stage C2 (about 0.15): Low below it, Medium from 1x to 2x, High 2x or more. These multiples were fixed before looking at results (config.RISK_HIGH_MULTIPLE). The script shows the observed failure rate per level as a descriptive check.

## Inspection checks and hospital manuals
Suggested checks come from docs/guidance/maintenance_guidance.csv.
- Columns: asset_type ("*" means all types), driver_group, inspection_check, source.
- The starter rows are generic text written for this project, labelled "Prototype generic guidance". They are NOT taken from any real manual.
- To use your hospital's manuals: paraphrase the relevant check in your own words (do not copy copyrighted manufacturer text), add or edit a row, and put the document name and section in the source column, for example "Hospital SOP-12 section 4 (paraphrased)".
- Keep the "*" row for every driver group, because it is the fallback.
- Manuals provide checks and wording. They are not training data and do not change the model.

## Limitations (state in the final report)
1. SIMULATED data. The model is modest (test ROC-AUC about 0.71); probabilities are modest.
2. SHAP explains the model's score, not the true cause of a failure.
3. Contributions are measured against an average training row, not against the asset's own history (the "vs baseline" features add some asset-specific context).
4. Risk levels are a simple, documented convention, not a clinical or engineering standard.
5. Inspection checks are generic prototype text until replaced with approved manual content.
6. Alerts support staff judgment and never replace it.
