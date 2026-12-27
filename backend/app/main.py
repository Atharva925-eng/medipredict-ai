"""MediPredict AI API (version 1). All data is SIMULATED.

Run from the project root:
    python -m uvicorn backend.app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import alerts, assets, history, queue, schedules, system
from backend.app.services.model_service import ModelNotReady

app = FastAPI(
    title="MediPredict AI API",
    version="0.1.0",
    description=(
        "Predictive maintenance decision support. All data is SIMULATED. "
        "Risk scores, alerts and rankings support, and never replace, staff judgment. "
        "No login exists yet: run locally only."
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


for module in (system, assets, history, alerts, queue, schedules):
    app.include_router(module.router)
