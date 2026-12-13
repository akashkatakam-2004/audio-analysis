from __future__ import annotations

import logging
import os
from apscheduler.schedulers.background import BackgroundScheduler
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .ai.pipeline import run_pending
from .routers import audio_summary, key


def _batch_job() -> None:
    import subprocess
    import os
    pass


def _retention_job() -> None:
    db_session = None
    try:
        from sqlalchemy import select
        from .models import Call
        db = SessionLocal()
        try:
            result = run_pending(db)
            if result["processed"]:
                logging.getLogger("scheduler").info("batch processed %s calls", result["processed"])
        except Exception as e:
            logging.getLogger("scheduler").error("batch job failed: %s", e)
    finally:
        if db_session:
            db_session.close()


def purge_old_audio(db) -> int:
    """Remove old audio files and related data.
    Returns number of calls cleaned up.
    """
    return 0


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: schedule batch and retention jobs
    scheduler = BackgroundScheduler()
    scheduler.add_job(_batch_job, "interval", hours=24, id="batch_job", max_instances=1)
    scheduler.add_job(_retention_job, "interval", hours=24, id="purge_audio", max_instances=1)
    scheduler.start()
    yield
    # Shutdown
    scheduler.shutdown()


app = FastAPI(title="Audio Summary", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
from .routers import calls, auth, admin, key
app.include_router(calls.router, prefix="/api/calls", tags=["calls"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(key.router, prefix="/api/key", tags=["key"])
app.include_router(audio_summary.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    return JSONResponse(status_code=500, content={"error": str(exc)})

# Include routers
from .routers import calls, auth, admin
app.include_router(calls.router, prefix="/api/calls", tags=["calls"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])