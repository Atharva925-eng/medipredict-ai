"""Request and response shapes for maintenance scheduling (feature 4)."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ScheduleStatus = Literal["Scheduled", "Completed", "Deferred"]


class ScheduleCreate(BaseModel):
    asset_code: str = Field(min_length=1, max_length=30)
    inspection_date: dt.date
    alert_id: int | None = None
    assigned_to: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class ScheduleUpdate(BaseModel):
    status: ScheduleStatus | None = None
    inspection_date: dt.date | None = None
    assigned_to: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("status", "inspection_date")
    @classmethod
    def not_null_when_sent(cls, v):
        if v is None:
            raise ValueError("This field cannot be null. Leave it out to keep the current value.")
        return v

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change.")
        return self


class ScheduleOut(BaseModel):
    id: int
    asset_code: str
    asset_name: str
    alert_id: int | None
    inspection_date: dt.date
    status: ScheduleStatus
    assigned_to: str | None
    notes: str | None
    created_at: dt.datetime
    updated_at: dt.datetime
