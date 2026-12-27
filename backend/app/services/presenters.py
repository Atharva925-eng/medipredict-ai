"""Turn database rows into JSON-friendly dictionaries."""

from backend.app.models.tables import Alert, Asset, MaintenanceSchedule

LOW_RISK_NOTE = "No inspection is suggested for Low risk."


def asset_dict(a: Asset) -> dict:
    return {
        "asset_code": a.asset_code,
        "asset_name": a.asset_name,
        "asset_type": a.asset_type,
        "area": a.area,
        "model_type": a.model_type,
        "install_year": a.install_year,
        "serial_number": a.serial_number,
        "criticality": a.criticality,
        "criticality_label": a.criticality_label,
        "service_interval_days": a.service_interval_days,
        "data_source": a.data_source,
    }


def alert_dict(alert: Alert, asset: Asset) -> dict:
    """Low-risk alerts carry no inspection checks, so staff are not sent to inspect healthy assets."""
    low = alert.risk_level == "Low"
    drivers = (
        [{k: v for k, v in d.items() if k != "recommended_check"} for d in alert.drivers]
        if low
        else alert.drivers
    )
    return {
        "alert_id": alert.id,
        "asset_code": asset.asset_code,
        "asset_name": asset.asset_name,
        "asset_type": asset.asset_type,
        "area": asset.area,
        "criticality": asset.criticality,
        "criticality_label": asset.criticality_label,
        "date": alert.alert_date,
        "risk_probability": alert.risk_probability,
        "risk_level": alert.risk_level,
        "alert_threshold": alert.alert_threshold,
        "flagged": alert.flagged,
        "explanation": alert.explanation,
        "drivers": drivers,
        "reducing_factors": alert.reducing_factors,
        "inspection_priorities": [] if low else alert.inspection_priorities,
        "inspection_note": LOW_RISK_NOTE if low else None,
        "disclaimer": alert.disclaimer,
    }


def schedule_brief(s: MaintenanceSchedule | None) -> dict | None:
    if s is None:
        return None
    return {
        "id": s.id,
        "status": s.status,
        "inspection_date": s.inspection_date,
        "assigned_to": s.assigned_to,
    }
