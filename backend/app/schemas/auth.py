"""Request and response shapes for login and user management."""

import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.app.core.security import validate_password

Role = Literal["administrator", "technician"]
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,50}$")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: dt.datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(max_length=50)
    full_name: str = Field(min_length=1, max_length=120)
    role: Role
    password: str = Field(min_length=1, max_length=200)

    @field_validator("username")
    @classmethod
    def clean_username(cls, v: str) -> str:
        v = v.strip().lower()
        if not USERNAME_RE.match(v):
            raise ValueError("Username must be 3-50 characters: letters, digits, dot, underscore or hyphen.")
        return v

    @model_validator(mode="after")
    def check_password(self):
        validate_password(self.password, self.username)
        return self


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Role | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("full_name", "role", "is_active", "new_password")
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


class ChangePassword(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)
