"""Password hashing and access tokens for MediPredict AI."""

import datetime as dt
import re

import bcrypt
import jwt

from backend.app.core.config import get_settings

ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_BYTES = 72  # bcrypt only uses the first 72 bytes


class AuthNotConfigured(RuntimeError):
    """Raised when SECRET_KEY in .env is missing or too weak."""


def ensure_auth_configured() -> str:
    key = get_settings().secret_key
    if key == "change-me" or len(key) < 32:
        raise AuthNotConfigured(
            "SECRET_KEY in .env is missing or too weak. Set a random value of at least 32 characters."
        )
    return key


def validate_password(password: str, username: str = "") -> str:
    """Raise ValueError with a clear message if the password is not acceptable."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password is too long ({MAX_PASSWORD_BYTES} bytes maximum).")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must contain at least one letter and one digit.")
    if username and password.lower() == username.lower():
        raise ValueError("Password must not be the same as the username.")
    return password


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password is too long ({MAX_PASSWORD_BYTES} bytes maximum).")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# Checked when a username does not exist, so unknown users take about as long as real ones.
DUMMY_HASH = bcrypt.hashpw(b"dummy-password-for-timing-only", bcrypt.gensalt()).decode("utf-8")


def create_access_token(user_id: int, minutes: int | None = None) -> str:
    key = ensure_auth_configured()
    now = dt.datetime.now(dt.timezone.utc)
    lifetime = get_settings().access_token_minutes if minutes is None else minutes
    payload = {"sub": str(user_id), "iat": now, "exp": now + dt.timedelta(minutes=lifetime)}
    return jwt.encode(payload, key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """Return the user id. Raises jwt.InvalidTokenError (or ValueError) if the token is not valid."""
    key = ensure_auth_configured()
    payload = jwt.decode(token, key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    return int(payload["sub"])
