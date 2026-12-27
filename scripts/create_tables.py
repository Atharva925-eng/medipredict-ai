"""
Create all MediPredict AI database tables (safe to run again: existing tables are kept).

Note: create_all never changes a table that already exists. If the table design changes
later, we will add a proper migration step.

Run from the project root:
    python scripts/create_tables.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect

from backend.app.db.base import Base
from backend.app.db.session import engine
from backend.app.models import tables  # noqa: F401  (registers the tables)


def main() -> None:
    print(f"Database: {engine.url.database} on {engine.url.host}")
    Base.metadata.create_all(engine)
    names = sorted(inspect(engine).get_table_names())
    print(f"Tables now in the database ({len(names)}):")
    for n in names:
        print(f"  - {n}")


if __name__ == "__main__":
    main()
