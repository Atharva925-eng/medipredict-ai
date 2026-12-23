"""
Stage A checks (no database password needed).
Run from the project root:  python -m pytest tests -v
"""

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    "module",
    ["xgboost", "shap", "joblib", "fastapi", "uvicorn", "sqlalchemy", "psycopg2", "pydantic_settings", "httpx"],
)
def test_package_imports(module):
    importlib.import_module(module)


def test_sqlalchemy_is_version_2():
    import sqlalchemy

    assert int(sqlalchemy.__version__.split(".")[0]) >= 2


@pytest.mark.parametrize(
    "folder",
    ["backend/app/api", "backend/app/core", "backend/app/db", "backend/app/models",
     "backend/app/schemas", "backend/app/services", "ml/data/simulated"],
)
def test_folders_exist(folder):
    assert (ROOT / folder).is_dir()


def test_scope_document_exists():
    text = (ROOT / "docs" / "scope_v1.md").read_text(encoding="utf-8")
    assert "SYNTHETIC" in text
    assert "Maintenance scheduling" in text


def test_env_example_has_no_real_password():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "YOUR_PASSWORD" in text
