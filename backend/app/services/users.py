"""User account helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import hash_password, validate_password
from backend.app.models.tables import User


class UserExists(Exception):
    """The username is already taken."""


def normalize_username(username: str) -> str:
    return username.strip().lower()


def create_user(db: Session, username: str, full_name: str, role: str, password: str) -> User:
    """Add a user to the session (the caller commits). The password is stored only as a bcrypt hash."""
    username = normalize_username(username)
    validate_password(password, username)
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise UserExists(username)
    user = User(
        username=username,
        full_name=full_name.strip(),
        role=role,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()
    return user
