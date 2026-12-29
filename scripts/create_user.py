"""
Create a user account. The password is typed with hidden input and stored only as a bcrypt hash.

Run from the project root, in YOUR OWN terminal:
    python scripts/create_user.py
"""

import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.security import validate_password
from backend.app.db.session import SessionLocal
from backend.app.models.tables import AuditLog
from backend.app.services.users import UserExists, create_user, normalize_username


def main() -> None:
    username = normalize_username(input("Username (3-50 chars: letters, digits, . _ -): "))
    if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
        sys.exit("Invalid username.")
    if username.startswith("test_"):
        sys.exit("Usernames starting with 'test_' are reserved for automated tests.")
    full_name = input("Full name: ").strip()
    if not full_name:
        sys.exit("Full name is required.")
    role = input("Role (administrator or technician): ").strip().lower()
    if role not in ("administrator", "technician"):
        sys.exit("Role must be administrator or technician.")
    password = getpass.getpass("Password (hidden): ")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    try:
        validate_password(password, username)
    except ValueError as exc:
        sys.exit(str(exc))

    with SessionLocal() as db:
        try:
            user = create_user(db, username, full_name, role, password)
        except UserExists:
            sys.exit("That username already exists.")
        db.add(
            AuditLog(
                action="user_created_by_script", entity="user", entity_id=str(user.id),
                details={"username": username, "role": role},
            )
        )
        db.commit()
    print(f"Created {role} account '{username}'.")


if __name__ == "__main__":
    main()
