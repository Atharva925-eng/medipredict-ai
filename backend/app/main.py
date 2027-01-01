"""MediPredict AI API (version 1). All data is SIMULATED.

Run from the project root:
    python -m uvicorn backend.app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import admin, alerts, assets, auth, history, imports, queue, schedules, system
from backend.app.api.auth_deps import get_current_user
from backend.app.core.security import AuthNotConfigured
from backend.app.services.model_service import ModelNotReady

app = FastAPI(
    title="MediPredict AI API",
    version="0.2.0",
    description=(
        "Predictive maintenance decision support. All data is SIMULATED. "
        "Risk scores, alerts and rankings support, and never replace, staff judgment. "
        "Login is required except for /api/health and /api/auth/login. Run locally only (no HTTPS yet)."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # the React dev server (later stage)
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ModelNotReady)
async def model_not_ready_handler(request: Request, exc: ModelNotReady):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(AuthNotConfigured)
async def auth_not_configured_handler(request: Request, exc: AuthNotConfigured):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # Never echo the submitted values back (they can contain passwords).
    errors = [{k: e[k] for k in ("loc", "msg", "type") if k in e} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


app.include_router(system.router)  # /api/health is public; dates and dashboard protect themselves
app.include_router(auth.router)  # login is public; the other auth routes protect themselves
app.include_router(admin.router)  # administrator only
app.include_router(imports.router)  # administrator only (CSV Data Import)
for module in (assets, history, alerts, queue, schedules):  # any logged-in user
    app.include_router(module.router, dependencies=[Depends(get_current_user)])
