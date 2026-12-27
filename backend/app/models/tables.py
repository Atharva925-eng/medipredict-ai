"""
Database tables for MediPredict AI (version 1).

Every data row has a data_source ('simulated' or 'imported'). Imported rows must
belong to an import batch, so an import can be audited and rolled back and the
two sources are never mixed silently.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base

RISK_LEVELS = ("Low", "Medium", "High")
SCHEDULE_STATUSES = ("Scheduled", "Completed", "Deferred")
EVENT_TYPES = ("preventive_service", "failure", "corrective_repair", "inspection")


def _in(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _source_checks(table: str):
    return (
        CheckConstraint("data_source IN ('simulated', 'imported')", name=f"ck_{table}_source"),
        CheckConstraint("data_source = 'simulated' OR batch_id IS NOT NULL", name=f"ck_{table}_batch"),
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ("administrator", "technician")), name="ck_users_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(_in("data_type", ("assets", "readings", "events")), name="ck_batches_type"),
        CheckConstraint(
            _in("status", ("pending", "validated", "imported", "rolled_back", "failed")),
            name="ck_batches_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data_type: Mapped[str] = mapped_column(String(20))
    source_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    rows_received: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rows_accepted: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_name: Mapped[str] = mapped_column(String(60), unique=True)
    model_name: Mapped[str] = mapped_column(String(60))
    feature_set: Mapped[str] = mapped_column(String(80))
    alert_threshold: Mapped[float] = mapped_column(Float)
    high_multiple: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("criticality BETWEEN 1 AND 3", name="ck_assets_criticality"),
        *_source_checks("assets"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_code: Mapped[str] = mapped_column(String(30), unique=True)
    asset_name: Mapped[str] = mapped_column(String(120))
    asset_type: Mapped[str] = mapped_column(String(40), index=True)
    area: Mapped[str] = mapped_column(String(60), index=True)
    model_type: Mapped[str] = mapped_column(String(40))
    install_year: Mapped[int] = mapped_column(Integer)
    serial_number: Mapped[str] = mapped_column(String(60))
    criticality: Mapped[int] = mapped_column(Integer)
    criticality_label: Mapped[str] = mapped_column(String(10))
    service_interval_days: Mapped[int] = mapped_column(Integer)
    data_source: Mapped[str] = mapped_column(String(12), default="simulated", server_default="simulated")
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailyReading(Base):
    __tablename__ = "daily_readings"
    __table_args__ = (
        UniqueConstraint("asset_id", "reading_date", name="uq_readings_asset_date"),
        *_source_checks("readings"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    reading_date: Mapped[date] = mapped_column(Date)
    usage_hours_today: Mapped[float] = mapped_column(Float)
    cumulative_operating_hours: Mapped[float] = mapped_column(Float)
    days_since_last_service: Mapped[int] = mapped_column(Integer)
    temperature_c: Mapped[float] = mapped_column(Float)
    vibration_mm_s: Mapped[float] = mapped_column(Float)
    error_count_daily: Mapped[int] = mapped_column(Integer)
    ambient_humidity_pct: Mapped[float] = mapped_column(Float)
    data_source: Mapped[str] = mapped_column(String(12), default="simulated", server_default="simulated")
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True, index=True)


class MaintenanceEvent(Base):
    __tablename__ = "maintenance_events"
    __table_args__ = (
        CheckConstraint(_in("event_type", EVENT_TYPES), name="ck_events_type"),
        Index("ix_events_asset_date", "asset_id", "event_date"),
        *_source_checks("events"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    event_date: Mapped[date] = mapped_column(Date)
    event_type: Mapped[str] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_source: Mapped[str] = mapped_column(String(12), default="simulated", server_default="simulated")
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True, index=True)


class RiskPrediction(Base):
    __tablename__ = "risk_predictions"
    __table_args__ = (
        UniqueConstraint("asset_id", "prediction_date", "model_version_id", name="uq_predictions"),
        CheckConstraint("risk_probability BETWEEN 0 AND 1", name="ck_predictions_probability"),
        CheckConstraint(_in("risk_level", RISK_LEVELS), name="ck_predictions_level"),
        Index("ix_predictions_asset_date", "asset_id", "prediction_date"),
        *_source_checks("predictions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    prediction_date: Mapped[date] = mapped_column(Date)
    risk_probability: Mapped[float] = mapped_column(Float)
    risk_level: Mapped[str] = mapped_column(String(10))
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    data_source: Mapped[str] = mapped_column(String(12), default="simulated", server_default="simulated")
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True, index=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("asset_id", "alert_date", "model_version_id", name="uq_alerts"),
        CheckConstraint("risk_probability BETWEEN 0 AND 1", name="ck_alerts_probability"),
        CheckConstraint(_in("risk_level", RISK_LEVELS), name="ck_alerts_level"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    alert_date: Mapped[date] = mapped_column(Date)
    risk_probability: Mapped[float] = mapped_column(Float)
    risk_level: Mapped[str] = mapped_column(String(10))
    alert_threshold: Mapped[float] = mapped_column(Float)
    flagged: Mapped[bool] = mapped_column(Boolean)
    explanation: Mapped[str] = mapped_column(Text)
    drivers: Mapped[list] = mapped_column(JSONB)
    reducing_factors: Mapped[list] = mapped_column(JSONB)
    inspection_priorities: Mapped[list] = mapped_column(JSONB)
    disclaimer: Mapped[str] = mapped_column(Text)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MaintenanceSchedule(Base):
    """Feature 4: an inspection date and status linked to an alert."""

    __tablename__ = "maintenance_schedules"
    __table_args__ = (CheckConstraint(_in("status", SCHEDULE_STATUSES), name="ck_schedules_status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    inspection_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="Scheduled", server_default="Scheduled")
    assigned_to: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
