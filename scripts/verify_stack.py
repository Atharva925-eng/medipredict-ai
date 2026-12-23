"""
Stage A environment check for the extended MediPredict AI scope.

Run from the project root:
    python scripts/verify_stack.py
"""

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# (import name, pip name)
PACKAGES = [
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("sklearn", "scikit-learn"),
    ("matplotlib", "matplotlib"),
    ("seaborn", "seaborn"),
    ("xgboost", "xgboost"),
    ("shap", "shap"),
    ("joblib", "joblib"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("sqlalchemy", "sqlalchemy"),
    ("psycopg2", "psycopg2-binary"),
    ("pydantic_settings", "pydantic-settings"),
    ("httpx", "httpx"),
    ("dotenv", "python-dotenv"),
    ("pytest", "pytest"),
]

REQUIRED_FOLDERS = [
    "backend/app/api",
    "backend/app/core",
    "backend/app/db",
    "backend/app/models",
    "backend/app/schemas",
    "backend/app/services",
    "ml/data/simulated",
    "ml/data/raw",
    "ml/data/processed",
    "ml/src",
    "ml/scripts",
    "ml/models",
    "docs",
    "tests",
]


def check_python_and_venv() -> bool:
    v = sys.version_info
    print(f"Python version : {v.major}.{v.minor}.{v.micro}")
    ok = (3, 10) <= (v.major, v.minor) < (3, 13)
    print("  [OK]" if ok else "  [WARN/FAIL] Use Python 3.10 to 3.12 for SHAP/XGBoost.")
    in_venv = sys.prefix != sys.base_prefix
    print(f"Virtual env    : {'active' if in_venv else 'NOT active'}")
    if not in_venv:
        print("  [FAIL] Activate with: .\\.venv\\Scripts\\Activate.ps1")
    return ok and in_venv


def check_packages() -> bool:
    print("Python packages:")
    all_ok = True
    for import_name, pip_name in PACKAGES:
        try:
            module = importlib.import_module(import_name)
            version = getattr(module, "__version__", "unknown")
            print(f"  [OK]   {pip_name:<18} {version}")
        except Exception as exc:  # noqa: BLE001
            print(f"  [FAIL] {pip_name:<18} {type(exc).__name__}")
            all_ok = False
    try:
        import sqlalchemy

        if int(sqlalchemy.__version__.split(".")[0]) < 2:
            print("  [FAIL] SQLAlchemy 2.x is required")
            all_ok = False
    except Exception:  # noqa: BLE001
        pass
    return all_ok


def tool_version(name: str) -> str | None:
    path = shutil.which(name)
    if not path:
        return None
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip()
    except Exception:  # noqa: BLE001
        return None


def check_node() -> bool:
    print("Node.js / npm:")
    node = tool_version("node")
    npm = tool_version("npm")
    ok = True
    if not node:
        print("  [FAIL] node not found. Install the LTS from https://nodejs.org")
        ok = False
    else:
        try:
            major = int(node.lstrip("v").split(".")[0])
        except ValueError:
            major = 0
        if major >= 18:
            print(f"  [OK]   node {node}")
        else:
            print(f"  [FAIL] node {node} is too old (need 18+)")
            ok = False
    if npm:
        print(f"  [OK]   npm {npm}")
    else:
        print("  [FAIL] npm not found")
        ok = False
    return ok


def check_database() -> bool:
    print("PostgreSQL connection:")
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        print("  [FAIL] .env file not found (copy .env.example to .env)")
        return False
    from dotenv import load_dotenv

    load_dotenv(env_file)
    url = os.getenv("DATABASE_URL", "")
    if not url or "YOUR_PASSWORD" in url:
        print("  [FAIL] DATABASE_URL is missing or still has YOUR_PASSWORD in .env")
        return False
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(url, connect_args={"connect_timeout": 5})
        with engine.connect() as conn:
            version = conn.execute(text("SELECT version()")).scalar()
        print(f"  [OK]   connected: {str(version).split(',')[0]}")
        return True
    except Exception as exc:  # noqa: BLE001
        first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
        print(f"  [FAIL] could not connect ({type(exc).__name__}): {first_line[:150]}")
        return False


def check_folders_and_docs() -> bool:
    print("Folders and documents:")
    all_ok = True
    for folder in REQUIRED_FOLDERS:
        exists = (PROJECT_ROOT / folder).is_dir()
        print(f"  [{'OK' if exists else 'FAIL'}]   {folder}")
        all_ok = all_ok and exists
    doc = (PROJECT_ROOT / "docs" / "scope_v1.md").is_file()
    print(f"  [{'OK' if doc else 'FAIL'}]   docs/scope_v1.md")
    return all_ok and doc


def main() -> int:
    print("=" * 52)
    print("MediPredict AI - Stage A environment check")
    print("=" * 52)
    results = [
        check_python_and_venv(),
        check_packages(),
        check_node(),
        check_database(),
        check_folders_and_docs(),
    ]
    print("=" * 52)
    if all(results):
        print("RESULT: ALL CHECKS PASSED. Stage A environment is ready.")
        return 0
    print("RESULT: SOME CHECKS FAILED. Fix the [FAIL] items above and rerun.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
