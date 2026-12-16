"""
Phase 1 environment check for MediPredict AI.

Run from the project root:
    python scripts/verify_environment.py
"""

import importlib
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
    ("dotenv", "python-dotenv"),
    ("pytest", "pytest"),
]

REQUIRED_FOLDERS = [
    "backend/app",
    "frontend",
    "ml/data/raw",
    "ml/data/interim",
    "ml/data/processed",
    "ml/src",
    "ml/scripts",
    "ml/models",
    "ml/reports/figures",
    "docs",
    "tests",
    "scripts",
]


def check_python() -> bool:
    version = sys.version_info
    print(f"Python version : {version.major}.{version.minor}.{version.micro}")
    ok = True
    if (version.major, version.minor) < (3, 10):
        print("  [FAIL] Python 3.10 or newer is required.")
        ok = False
    elif (version.major, version.minor) >= (3, 13):
        print("  [WARN] Python 3.13+ may cause install problems with SHAP/XGBoost later.")
        print("         Python 3.11 or 3.12 is recommended.")
    else:
        print("  [OK]")
    return ok


def check_virtualenv() -> bool:
    in_venv = sys.prefix != sys.base_prefix
    print(f"Virtual env    : {'active' if in_venv else 'NOT active'}")
    if in_venv:
        print("  [OK]")
    else:
        print("  [FAIL] Activate it with: .\\.venv\\Scripts\\Activate.ps1")
    return in_venv


def check_packages() -> bool:
    print("Packages:")
    all_ok = True
    for import_name, pip_name in PACKAGES:
        try:
            module = importlib.import_module(import_name)
            version = getattr(module, "__version__", "unknown")
            print(f"  [OK]   {pip_name:<14} {version}")
        except ImportError:
            print(f"  [FAIL] {pip_name:<14} not installed")
            all_ok = False
    return all_ok


def check_folders() -> bool:
    print("Folders:")
    all_ok = True
    for folder in REQUIRED_FOLDERS:
        exists = (PROJECT_ROOT / folder).is_dir()
        print(f"  [{'OK' if exists else 'FAIL'}]   {folder}")
        all_ok = all_ok and exists
    return all_ok


def smoke_test() -> bool:
    """Tiny test that the ML stack works. Uses random toy data only;
    the number it prints has NOTHING to do with this project's results."""
    print("ML stack smoke test (random toy data, not project data):")
    try:
        import matplotlib

        matplotlib.use("Agg")  # no pop-up windows
        import matplotlib.pyplot as plt  # noqa: F401
        import pandas as pd
        from sklearn.datasets import make_classification
        from sklearn.linear_model import LogisticRegression

        X, y = make_classification(n_samples=200, n_features=5, random_state=42)
        df = pd.DataFrame(X, columns=[f"f{i}" for i in range(5)])
        model = LogisticRegression().fit(df, y)
        _ = model.predict_proba(df)
        print("  [OK]   pandas + scikit-learn + matplotlib work together")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  [FAIL] {exc}")
        return False


def main() -> int:
    print("=" * 50)
    print("MediPredict AI - Phase 1 environment check")
    print("=" * 50)
    results = [
        check_python(),
        check_virtualenv(),
        check_packages(),
        check_folders(),
        smoke_test(),
    ]
    print("=" * 50)
    if all(results):
        print("RESULT: ALL CHECKS PASSED. Phase 1 environment is ready.")
        return 0
    print("RESULT: SOME CHECKS FAILED. Fix the [FAIL] items above and rerun.")
    return 1


if __name__ == "__main__":
    sys.exit(main())